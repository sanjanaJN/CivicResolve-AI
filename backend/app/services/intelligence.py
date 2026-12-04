from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.models import CivicIssue, IssueEvidence, User, WorkOrder, WorkerProfile
from app.services.ai_vision import ImageFingerprint
from app.services.duplicate_detector import compute_visual_similarity
from app.services.geo import haversine_meters, is_within_bengaluru


def analyze_report_integrity(
    db: Session,
    user: User,
    fingerprint: ImageFingerprint,
    latitude: float,
    longitude: float,
) -> list[dict]:
    """
    False Report & Abuse Detection.
    Flags suspicious patterns for human official review without auto-rejecting.
    """
    flags: list[dict] = []

    if not (-90.0 <= latitude <= 90.0 and -180.0 <= longitude <= 180.0) or (
        abs(latitude) < 0.001 and abs(longitude) < 0.001
    ):
        flags.append(
            {
                "code": "INVALID_OR_NULL_GPS",
                "severity": "high",
                "message": "Reported coordinates are invalid or at Null Island (0,0).",
            }
        )
    elif not is_within_bengaluru(latitude, longitude):
        flags.append(
            {
                "code": "OUTSIDE_DEMO_GEOFENCE",
                "severity": "medium",
                "message": "Coordinates lie outside the Bengaluru demonstration jurisdiction; verify locality.",
            }
        )

    if fingerprint.color_std < 6.0:
        flags.append(
            {
                "code": "LOW_VARIANCE_IMAGE",
                "severity": "medium",
                "message": "Uploaded image is nearly uniform/blank; could be obscured lens or invalid photo.",
            }
        )

    # Check if exact same image SHA-256 was previously rejected
    prior_same = (
        db.query(IssueEvidence)
        .join(CivicIssue, IssueEvidence.issue_id == CivicIssue.id)
        .filter(
            IssueEvidence.image_sha256 == fingerprint.sha256,
            CivicIssue.status == "Rejected",
        )
        .first()
    )
    if prior_same:
        flags.append(
            {
                "code": "PREVIOUSLY_REJECTED_MEDIA",
                "severity": "high",
                "message": "Exact image file matches a previously rejected submission.",
            }
        )

    # Burst spam check: >= 4 reports in last 10 minutes
    ten_mins_ago = datetime.now(timezone.utc) - timedelta(minutes=10)
    recent_count = (
        db.query(CivicIssue)
        .filter(
            CivicIssue.reporter_id == user.id,
            CivicIssue.created_at >= ten_mins_ago,
        )
        .count()
    )
    if recent_count >= 4:
        flags.append(
            {
                "code": "RAPID_SUBMISSION_BURST",
                "severity": "medium",
                "message": f"User submitted {recent_count} reports within 10 minutes; verify against spam.",
            }
        )

    return flags


def check_resolution_authenticity(
    before_evidence: Optional[IssueEvidence],
    after_fingerprint: ImageFingerprint,
) -> dict:
    """
    Compares Before and After images to detect identical re-uploads or unrelated scenes.
    """
    if not before_evidence:
        return {
            "status": "no_before_reference",
            "visual_similarity": None,
            "requires_manual_audit": True,
            "summary": "No baseline 'before' image available for automated comparison; human review required.",
        }

    sim = compute_visual_similarity(
        before_evidence.image_embedding,
        before_evidence.image_phash,
        after_fingerprint.embedding,
        after_fingerprint.phash,
    )
    if before_evidence.image_sha256 == after_fingerprint.sha256 or sim >= 0.94:
        return {
            "status": "suspicious_identical_photo",
            "visual_similarity": sim,
            "requires_manual_audit": True,
            "summary": (
                f"Warning: Completion photo is {sim*100:.0f}% similar to original problem photo. "
                "Possible duplicate/unchanged upload — manual inspection required."
            ),
        }
    if sim < 0.14:
        return {
            "status": "low_scene_continuity",
            "visual_similarity": sim,
            "requires_manual_audit": True,
            "summary": (
                f"Notice: Visual scene continuity is low ({sim*100:.0f}%). "
                "Verify that the completion photo was captured at the exact repair site."
            ),
        }
    return {
        "status": "repair_change_detected",
        "visual_similarity": sim,
        "requires_manual_audit": False,
        "summary": (
            f"Before/after comparison shows structural change (scene continuity {sim*100:.0f}%). "
            "Ready for official and citizen verification."
        ),
    }


def evaluate_evidence_freshness(issue: CivicIssue, stale_days: int = 30) -> str:
    """
    Checks freshness without deleting historical evidence.
    """
    ref_time = issue.latest_verified_at or issue.created_at
    if ref_time.tzinfo is None:
        ref_time = ref_time.replace(tzinfo=timezone.utc)
    age_days = (datetime.now(timezone.utc) - ref_time).total_seconds() / 86400.0
    if age_days >= stale_days and issue.status not in ("Resolved", "Rejected"):
        return "Potentially Stale"
    return issue.evidence_freshness_status or "Fresh"


def recommend_workers_for_issue(db: Session, issue: CivicIssue) -> list[dict]:
    """
    Smart Resource Allocation: ranks field workers by department/skill match,
    availability, active workload, and Haversine distance.
    """
    workers = db.query(WorkerProfile).all()
    recommendations: list[dict] = []

    for wp in workers:
        user = wp.user
        if not user or not user.is_active:
            continue

        active_orders = (
            db.query(WorkOrder)
            .filter(
                WorkOrder.assigned_worker_id == user.id,
                WorkOrder.status.in_(["Assigned", "Accepted", "In Progress"]),
            )
            .count()
        )

        # Skill & Department match (0-35)
        skill_score = 10.0
        reasons: list[str] = []
        if wp.department_id and issue.department_id == wp.department_id:
            skill_score += 15.0
            reasons.append("Matched department")
        if any(issue.category.lower() in s.lower() or s.lower() in issue.category.lower() for s in (wp.skills or [])):
            skill_score += 10.0
            reasons.append("Relevant field skill")

        # Availability & Workload (0-30)
        avail_map = {"available": 25.0, "busy": 12.0, "off_duty": 0.0}
        avail_score = max(0.0, avail_map.get(wp.availability_status, 10.0) - active_orders * 4.0)
        reasons.append(f"{wp.availability_status} ({active_orders} active task(s))")

        # Proximity (0-25)
        dist_km: Optional[float] = None
        if wp.current_lat is not None and wp.current_lng is not None:
            dist_m = haversine_meters(issue.latitude, issue.longitude, wp.current_lat, wp.current_lng)
            dist_km = round(dist_m / 1000.0, 2)
            prox_score = max(0.0, 25.0 - dist_km * 2.0)
            reasons.append(f"{dist_km:.1f} km away")
        else:
            prox_score = 10.0

        # Track record (0-10)
        rating_score = min(10.0, ((wp.avg_rating or 4.2) / 5.0) * 10.0)

        total = round(skill_score + avail_score + prox_score + rating_score, 1)
        recommendations.append(
            {
                "worker_id": user.id,
                "worker_name": user.full_name,
                "employee_code": wp.employee_code,
                "department_id": wp.department_id,
                "zone": wp.zone,
                "availability_status": wp.availability_status,
                "active_work_orders": active_orders,
                "distance_km": dist_km,
                "skills": wp.skills or [],
                "recommendation_score": total,
                "reason": "; ".join(reasons),
            }
        )

    recommendations.sort(key=lambda r: r["recommendation_score"], reverse=True)
    return recommendations
