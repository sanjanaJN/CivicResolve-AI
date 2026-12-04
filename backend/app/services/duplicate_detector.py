from typing import Optional

import numpy as np
from sqlalchemy.orm import Session

from app.models import CivicIssue, IssueEvidence
from app.services.geo import bounding_box, haversine_meters

COMPATIBLE_CATEGORY_GROUPS = [
    {"Road Damage", "Broken Footpaths"},
    {"Waterlogging & Flooding", "Damaged Drainage", "Water Leakage"},
    {"Garbage Accumulation", "Public Sanitation"},
]


def categories_compatible(cat_a: str, cat_b: str) -> bool:
    if cat_a == cat_b:
        return True
    for grp in COMPATIBLE_CATEGORY_GROUPS:
        if cat_a in grp and cat_b in grp:
            return True
    return False


def cosine_similarity(vec_a: Optional[list[float]], vec_b: Optional[list[float]]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    a = np.asarray(vec_a, dtype=np.float32)
    b = np.asarray(vec_b, dtype=np.float32)
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom < 1e-8:
        return 0.0
    return float(np.clip(np.dot(a, b) / denom, 0.0, 1.0))


def phash_similarity(hash_a: Optional[str], hash_b: Optional[str]) -> float:
    if not hash_a or not hash_b or len(hash_a) != len(hash_b):
        return 0.0
    try:
        xor_val = int(hash_a, 16) ^ int(hash_b, 16)
        dist = xor_val.bit_count()
        total_bits = len(hash_a) * 4
        return max(0.0, 1.0 - (dist / total_bits))
    except ValueError:
        return 0.0


def compute_visual_similarity(
    emb_a: Optional[list[float]],
    phash_a: Optional[str],
    emb_b: Optional[list[float]],
    phash_b: Optional[str],
) -> float:
    cos_sim = cosine_similarity(emb_a, emb_b)
    p_sim = phash_similarity(phash_a, phash_b)
    if emb_a and emb_b and phash_a and phash_b:
        return round(0.65 * cos_sim + 0.35 * p_sim, 3)
    if emb_a and emb_b:
        return round(cos_sim, 3)
    if phash_a and phash_b:
        return round(p_sim, 3)
    return 0.0


def find_duplicate_candidates(
    db: Session,
    latitude: float,
    longitude: float,
    category: str,
    embedding: Optional[list[float]],
    phash: Optional[str],
    exclude_issue_id: Optional[str] = None,
    search_radius_meters: float = 120.0,
) -> list[dict]:
    """
    Compares GPS distance, visual embedding + perceptual hash similarity, and category.
    Explicitly preserves nearby-but-distinct issues (e.g. two separate potholes on the same street).
    """
    min_lat, max_lat, min_lng, max_lng = bounding_box(latitude, longitude, search_radius_meters)
    candidates = (
        db.query(CivicIssue)
        .filter(
            CivicIssue.is_master == True,  # noqa: E712
            CivicIssue.status.notin_(["Rejected"]),
            CivicIssue.latitude >= min_lat,
            CivicIssue.latitude <= max_lat,
            CivicIssue.longitude >= min_lng,
            CivicIssue.longitude <= max_lng,
        )
        .all()
    )

    matches: list[dict] = []
    for issue in candidates:
        if exclude_issue_id and issue.id == exclude_issue_id:
            continue
        dist_m = haversine_meters(latitude, longitude, issue.latitude, issue.longitude)
        if dist_m > search_radius_meters:
            continue

        # Best visual match across master issue's stored evidence
        best_visual = 0.0
        evidences = (
            db.query(IssueEvidence)
            .filter(IssueEvidence.issue_id == issue.id)
            .all()
        )
        for ev in evidences:
            sim = compute_visual_similarity(embedding, phash, ev.image_embedding, ev.image_phash)
            if sim > best_visual:
                best_visual = sim

        cat_exact = issue.category == category
        cat_compat = categories_compatible(issue.category, category)

        # Spatial proximity score (0..1)
        spatial_score = max(0.0, 1.0 - (dist_m / search_radius_meters))

        # IMPORTANT RULE: GPS proximity alone never yields high duplicate confidence
        if not evidences or (not embedding and not phash):
            # Missing visual features -> conservative uncertain ceiling
            combined_conf = round(0.35 * spatial_score + (0.20 if cat_exact else 0.0), 3)
            classification = "uncertain_review"
            rationale = (
                f"Located {dist_m:.1f}m away, but visual comparison could not be completed; "
                "requires official verification before merging."
            )
        else:
            cat_bonus = 0.20 if cat_exact else (0.10 if cat_compat else 0.0)
            combined_conf = round(
                min(0.99, 0.50 * best_visual + 0.30 * spatial_score + cat_bonus),
                3,
            )
            if dist_m <= 50.0 and cat_compat and best_visual >= 0.72:
                classification = "likely_duplicate"
                rationale = (
                    f"Strong visual similarity ({best_visual * 100:.0f}%) within {dist_m:.1f}m "
                    f"and matching category ({issue.category}). Likely the same physical issue."
                )
            elif dist_m <= 75.0 and best_visual >= 0.55 and cat_compat:
                classification = "uncertain_review"
                rationale = (
                    f"Moderate visual match ({best_visual * 100:.0f}%) at {dist_m:.1f}m. "
                    "Flagged for official review before merging."
                )
            else:
                classification = "nearby_distinct"
                rationale = (
                    f"Nearby ({dist_m:.1f}m away), but visual similarity is low ({best_visual * 100:.0f}%) "
                    f"or category differs ({issue.category}). Treated as a distinct nearby problem."
                )

        matches.append(
            {
                "master_issue_id": issue.id,
                "complaint_code": issue.complaint_code,
                "title": issue.title,
                "category": issue.category,
                "status": issue.status,
                "supporting_count": issue.supporting_count,
                "first_reported_at": issue.created_at,
                "distance_meters": round(dist_m, 1),
                "visual_similarity": round(best_visual, 3),
                "category_match": cat_exact,
                "duplicate_confidence": combined_conf,
                "classification": classification,
                "rationale": rationale,
                "thumbnail_url": evidences[0].image_url if evidences else None,
            }
        )

    matches.sort(key=lambda m: m["duplicate_confidence"], reverse=True)
    return matches
