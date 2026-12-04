from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.models import CivicIssue, PriorityAssessment
from app.services.geo import find_nearby_amenities, has_any_geo_reference_coverage

DEFAULT_WEIGHTS = {
    "severity": 0.30,
    "sensitive_proximity": 0.20,
    "traffic_exposure": 0.15,
    "confirmation_count": 0.15,
    "issue_age": 0.10,
    "public_safety": 0.10,
}

SEVERITY_BASE = {
    "Critical": 95.0,
    "High": 78.0,
    "Medium": 52.0,
    "Low": 26.0,
}

SAFETY_RISK_BY_CATEGORY = {
    "Fallen Trees": 90.0,
    "Damaged Drainage": 88.0,
    "Waterlogging & Flooding": 84.0,
    "Broken Streetlights": 76.0,
    "Road Damage": 74.0,
    "Water Leakage": 62.0,
    "Broken Footpaths": 66.0,
    "Public Sanitation": 64.0,
    "Garbage Accumulation": 52.0,
    "Other Civic Infrastructure": 45.0,
}


def priority_level_from_score(score: float) -> str:
    if score >= 76.0:
        return "Critical"
    if score >= 56.0:
        return "High"
    if score >= 35.0:
        return "Medium"
    return "Low"


def calculate_priority(
    db: Session,
    issue: CivicIssue,
    weights: Optional[dict[str, float]] = None,
) -> PriorityAssessment:
    w = dict(DEFAULT_WEIGHTS)
    if weights:
        w.update(weights)

    explanations: list[str] = []
    unknown_factors: list[dict] = []

    # 1. Severity (0-100)
    sev_score = SEVERITY_BASE.get(issue.severity, 50.0)
    explanations.append(f"Severity '{issue.severity}' contributes {sev_score:.0f}/100 (weight {int(w['severity']*100)}%).")

    # 2. Sensitive Location Proximity (0-100) using real GeographicReferenceData
    has_coverage = has_any_geo_reference_coverage(db, issue.latitude, issue.longitude, radius_meters=3000.0)
    nearby = find_nearby_amenities(db, issue.latitude, issue.longitude, radius_meters=700.0)
    sensitive = [a for a in nearby if a["amenity_type"] in ("school", "hospital", "transit")]
    arterials = [a for a in nearby if a["amenity_type"] == "arterial_road"]

    sensitive_score: Optional[float] = None
    if not has_coverage:
        unknown_factors.append(
            {
                "factor": "Sensitive Location Proximity",
                "reason": (
                    "No verified school, hospital, or transit dataset coverage within 3 km of these coordinates. "
                    "Marked as Unknown instead of fabricating proximity data."
                ),
            }
        )
    elif sensitive:
        closest = sensitive[0]
        dist = closest["distance_meters"]
        # 0m -> 100, 700m -> 25
        sensitive_score = round(max(25.0, 100.0 - (dist / 700.0) * 75.0), 1)
        explanations.append(
            f"Located {dist:.0f}m from {closest['name']} ({closest['amenity_type']}, source: {closest['source_name']}), "
            f"yielding Sensitive Proximity {sensitive_score:.0f}/100."
        )
    else:
        sensitive_score = 18.0
        explanations.append(
            "Verified geographic reference dataset available within 3 km; no schools, hospitals, or transit hubs within 700m (18/100)."
        )

    # 3. Traffic and Pedestrian Exposure (0-100)
    if arterials:
        road_imp = arterials[0].get("road_importance") or "secondary"
        if road_imp == "primary":
            traffic_score = 88.0
        elif road_imp == "secondary":
            traffic_score = 68.0
        else:
            traffic_score = 42.0
        explanations.append(
            f"Near {arterials[0]['name']} ({road_imp} corridor at {arterials[0]['distance_meters']:.0f}m) -> Traffic/Pedestrian Exposure {traffic_score:.0f}/100."
        )
    elif sensitive:
        traffic_score = 72.0
        explanations.append("Elevated pedestrian footfall inferred from nearby public facility (72/100).")
    else:
        traffic_score = 45.0
        explanations.append("Standard urban corridor exposure baseline (45/100; specific road-count sensor unavailable).")

    # 4. Issue Confirmation Count (0-100)
    confirmations = max(1, issue.supporting_count or 1)
    conf_score = round(min(100.0, 20.0 + (confirmations - 1) * 20.0), 1)
    explanations.append(f"{confirmations} citizen confirmation(s) -> Confirmation score {conf_score:.0f}/100.")

    # 5. Issue Age (0-100)
    now = datetime.now(timezone.utc)
    created = issue.created_at if issue.created_at.tzinfo else issue.created_at.replace(tzinfo=timezone.utc)
    age_hours = max(0.0, (now - created).total_seconds() / 3600.0)
    age_score = round(min(100.0, 15.0 + (age_hours / 168.0) * 85.0), 1)
    explanations.append(f"Unresolved for {age_hours:.1f} hours -> Issue Age score {age_score:.0f}/100.")

    # 6. Public Safety Risk (0-100)
    safety_base = SAFETY_RISK_BY_CATEGORY.get(issue.category, 50.0)
    if issue.reopened_count > 0:
        safety_base = min(100.0, safety_base + 12.0)
        explanations.append(f"Recurring issue (reopened {issue.reopened_count}x) adds +12 safety risk.")
    safety_score = round(safety_base, 1)
    explanations.append(f"Category hazard profile ({issue.category}) -> Public Safety Risk {safety_score:.0f}/100.")

    # Weighted sum — redistribute unknown factor weight proportionally without fabricating data
    components = {
        "severity": (sev_score, w["severity"]),
        "traffic_exposure": (traffic_score, w["traffic_exposure"]),
        "confirmation_count": (conf_score, w["confirmation_count"]),
        "issue_age": (age_score, w["issue_age"]),
        "public_safety": (safety_score, w["public_safety"]),
    }
    if sensitive_score is not None:
        components["sensitive_proximity"] = (sensitive_score, w["sensitive_proximity"])

    active_weight_sum = sum(wt for _, wt in components.values())
    total_score = round(
        sum(val * (wt / active_weight_sum) for val, wt in components.values()),
        1,
    )
    level = priority_level_from_score(total_score)

    if sensitive_score is None:
        explanations.append(
            "Because Sensitive Location Proximity is Unknown, its 20% weight was normalized proportionally across known factors."
        )

    assessment = PriorityAssessment(
        issue_id=issue.id,
        total_score=total_score,
        priority_level=level,
        severity_score=sev_score,
        sensitive_proximity_score=sensitive_score,
        traffic_exposure_score=traffic_score,
        confirmation_count_score=conf_score,
        issue_age_score=age_score,
        public_safety_score=safety_score,
        weights_used=w,
        explanations=explanations,
        unknown_factors=unknown_factors,
        is_override=False,
    )
    db.add(assessment)
    return assessment
