import csv
from datetime import datetime, timezone
import io
import json
from typing import Optional

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models import CivicIssue, DatasetSource, GeographicReferenceData, StatusHistory
from app.services.geo import infer_bengaluru_ward
from app.services.priority_engine import calculate_priority


def import_dataset(
    db: Session,
    dataset_name: str,
    source_tier: str,
    format_type: str,
    target_kind: str,
    content: str,
    source_url: Optional[str] = None,
    notes: Optional[str] = None,
) -> dict:
    now = datetime.now(timezone.utc)
    records = _parse_records(format_type, content)
    if not records:
        raise ValueError("No valid records with latitude/longitude found in uploaded dataset.")

    inserted = 0
    if target_kind == "amenities":
        for rec in records:
            lat = _to_float(rec.get("latitude") or rec.get("lat"))
            lng = _to_float(rec.get("longitude") or rec.get("lng") or rec.get("lon"))
            if lat is None or lng is None:
                continue
            item = GeographicReferenceData(
                name=str(rec.get("name") or rec.get("title") or "Civic Landmark")[:160],
                amenity_type=str(rec.get("amenity_type") or rec.get("type") or "school")[:48],
                latitude=lat,
                longitude=lng,
                ward=str(rec.get("ward") or infer_bengaluru_ward(lat, lng))[:80],
                road_importance=rec.get("road_importance"),
                source_tier=source_tier,
                source_name=dataset_name[:160],
                source_url=source_url,
                retrieved_at=now,
            )
            db.add(item)
            inserted += 1
    else:
        for idx, rec in enumerate(records):
            lat = _to_float(rec.get("latitude") or rec.get("lat"))
            lng = _to_float(rec.get("longitude") or rec.get("lng") or rec.get("lon"))
            if lat is None or lng is None:
                continue
            code = f"CR-IMP-{int(now.timestamp())}-{idx + 1}"
            issue = CivicIssue(
                complaint_code=code,
                title=str(rec.get("title") or rec.get("category") or "Imported Civic Issue")[:180],
                description=str(rec.get("description") or "Imported from external civic dataset."),
                category=str(rec.get("category") or "Other Civic Infrastructure")[:48],
                subcategory=rec.get("subcategory"),
                severity=str(rec.get("severity") or "Medium")[:24],
                status="Priority Assigned",
                latitude=lat,
                longitude=lng,
                address=str(rec.get("address") or "Bengaluru, Karnataka")[:240],
                ward=str(rec.get("ward") or infer_bengaluru_ward(lat, lng))[:80],
                data_source_tier=source_tier,
                data_source_name=dataset_name[:120],
                retrieved_at=now,
                verification_status="Verified" if source_tier == "official_verified" else "Pending",
            )
            db.add(issue)
            db.flush()
            db.add(
                StatusHistory(
                    issue_id=issue.id,
                    from_status=None,
                    to_status="Priority Assigned",
                    changed_by_role="system",
                    note=f"Ingested from {source_tier} dataset '{dataset_name}'.",
                )
            )
            calculate_priority(db, issue)
            inserted += 1

    ds = DatasetSource(
        name=dataset_name,
        source_tier=source_tier,
        format_type=format_type,
        source_url=source_url,
        record_count=inserted,
        notes=notes,
        retrieved_at=now,
    )
    db.add(ds)
    db.commit()
    return {
        "dataset_id": ds.id,
        "dataset_name": dataset_name,
        "source_tier": source_tier,
        "records_imported": inserted,
        "retrieved_at": now.isoformat(),
    }


def fetch_overpass_bengaluru(db: Session, amenity_type: str = "hospital", limit: int = 25) -> dict:
    """
    Live OpenStreetMap Overpass API fetcher for Bengaluru schools or hospitals.
    Fails gracefully if offline or rate-limited without inventing fake records.
    """
    query = f"""
    [out:json][timeout:15];
    area["name"="Bengaluru"]->.searchArea;
    (
      node["amenity"="{amenity_type}"](area.searchArea);
      way["amenity"="{amenity_type}"](area.searchArea);
    );
    out center {limit};
    """
    try:
        resp = httpx.post(settings.OVERPASS_ENDPOINT, data={"data": query}, timeout=18.0)
        resp.raise_for_status()
        elements = resp.json().get("elements", [])
    except Exception as exc:
        raise RuntimeError(
            f"Unable to reach OpenStreetMap Overpass API ({type(exc).__name__}). "
            "Existing verified/public reference data remains active."
        ) from exc

    now = datetime.now(timezone.utc)
    inserted = 0
    for el in elements[:limit]:
        tags = el.get("tags") or {}
        name = tags.get("name")
        lat = el.get("lat") or (el.get("center") or {}).get("lat")
        lng = el.get("lon") or (el.get("center") or {}).get("lon")
        if not name or lat is None or lng is None:
            continue
        exists = (
            db.query(GeographicReferenceData)
            .filter(
                GeographicReferenceData.name == name[:160],
                GeographicReferenceData.amenity_type == amenity_type,
            )
            .first()
        )
        if exists:
            continue
        db.add(
            GeographicReferenceData(
                name=name[:160],
                amenity_type=amenity_type,
                latitude=float(lat),
                longitude=float(lng),
                ward=infer_bengaluru_ward(float(lat), float(lng)),
                source_tier="public_sourced",
                source_name="OpenStreetMap Overpass API (Bengaluru)",
                source_url="https://www.openstreetmap.org",
                retrieved_at=now,
            )
        )
        inserted += 1

    ds = DatasetSource(
        name=f"OSM Overpass Bengaluru ({amenity_type})",
        source_tier="public_sourced",
        format_type="overpass",
        source_url=settings.OVERPASS_ENDPOINT,
        record_count=inserted,
        notes=f"Live Overpass query for amenity={amenity_type} inside Bengaluru boundary.",
        retrieved_at=now,
    )
    db.add(ds)
    db.commit()
    return {
        "dataset_id": ds.id,
        "records_imported": inserted,
        "source_tier": "public_sourced",
        "retrieved_at": now.isoformat(),
    }


def _parse_records(format_type: str, content: str) -> list[dict]:
    if format_type == "csv":
        reader = csv.DictReader(io.StringIO(content.strip()))
        return [dict(row) for row in reader]
    if format_type == "geojson":
        data = json.loads(content)
        features = data.get("features") if isinstance(data, dict) else []
        out = []
        for feat in features or []:
            props = dict(feat.get("properties") or {})
            geom = feat.get("geometry") or {}
            coords = geom.get("coordinates") or []
            if geom.get("type") == "Point" and len(coords) >= 2:
                props["longitude"] = coords[0]
                props["latitude"] = coords[1]
            out.append(props)
        return out
    raise ValueError("Unsupported format_type. Use 'csv' or 'geojson'.")


def _to_float(val) -> Optional[float]:
    try:
        return float(val) if val is not None and str(val).strip() != "" else None
    except (TypeError, ValueError):
        return None
