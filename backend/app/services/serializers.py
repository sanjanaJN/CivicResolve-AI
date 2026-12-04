from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.models import (
    CivicIssue,
    DuplicateRelationship,
    IssueEvidence,
    PriorityAssessment,
    User,
    WorkOrder,
)
from app.services.civic_assistant import compute_deadline_info
from app.services.geo import build_navigation_url, find_nearby_amenities
from app.services.intelligence import evaluate_evidence_freshness


def _iso(dt: Optional[datetime]) -> Optional[str]:
    if not dt:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def serialize_user(user: User) -> dict:
    data = {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "phone": user.phone,
        "ward": user.citizen_profile.ward if user.citizen_profile else None,
        "employee_code": user.worker_profile.employee_code if user.worker_profile else None,
        "zone": user.worker_profile.zone if user.worker_profile else None,
        "availability_status": (
            user.worker_profile.availability_status if user.worker_profile else None
        ),
    }
    return data


def serialize_issue_summary(
    db: Session,
    issue: CivicIssue,
    include_reporter: bool = False,
    current_user_id: Optional[str] = None,
) -> dict:
    latest_priority: Optional[PriorityAssessment] = (
        issue.priority_assessments[0] if issue.priority_assessments else None
    )
    latest_analysis = issue.ai_analyses[-1] if issue.ai_analyses else None
    latest_wo: Optional[WorkOrder] = issue.work_orders[0] if issue.work_orders else None
    before_imgs = [e for e in issue.evidence_items if e.evidence_type in ("before", "supporting")]
    after_imgs = [e for e in issue.evidence_items if e.evidence_type == "after"]

    freshness = evaluate_evidence_freshness(issue)

    data = {
        "id": issue.id,
        "complaint_code": issue.complaint_code,
        "title": issue.title,
        "description": issue.description,
        "category": issue.category,
        "subcategory": issue.subcategory,
        "severity": issue.severity,
        "status": issue.status,
        "verification_status": issue.verification_status,
        "latitude": issue.latitude,
        "longitude": issue.longitude,
        "address": issue.address,
        "ward": issue.ward,
        "is_master": issue.is_master,
        "master_issue_id": issue.master_issue_id,
        "supporting_count": issue.supporting_count,
        "reopened_count": issue.reopened_count,
        "evidence_freshness_status": freshness,
        "is_flagged_suspicious": issue.is_flagged_suspicious,
        "abuse_flags": issue.abuse_flags or [],
        "data_source_tier": issue.data_source_tier,
        "data_source_name": issue.data_source_name,
        "retrieved_at": _iso(issue.retrieved_at),
        "estimated_resolution_at": _iso(issue.estimated_resolution_at),
        "created_at": _iso(issue.created_at),
        "updated_at": _iso(issue.updated_at),
        "resolved_at": _iso(issue.resolved_at),
        "latest_verified_at": _iso(issue.latest_verified_at),
        "department": (
            {"id": issue.department.id, "code": issue.department.code, "name": issue.department.name}
            if issue.department
            else None
        ),
        "priority": (
            {
                "total_score": latest_priority.total_score,
                "priority_level": latest_priority.priority_level,
                "is_override": latest_priority.is_override,
                "unknown_factors": latest_priority.unknown_factors or [],
            }
            if latest_priority
            else None
        ),
        "ai_summary": (
            {
                "detected_category": latest_analysis.detected_category,
                "confidence_score": latest_analysis.confidence_score,
                "is_simulated": latest_analysis.is_simulated,
                "adapter_name": latest_analysis.adapter_name,
            }
            if latest_analysis
            else None
        ),
        "thumbnail_url": before_imgs[0].image_url if before_imgs else None,
        "after_thumbnail_url": after_imgs[-1].image_url if after_imgs else None,
        "evidence_count": len(issue.evidence_items),
        "follower_count": len(issue.followers),
        "is_following": (
            any(f.user_id == current_user_id for f in issue.followers)
            if current_user_id
            else False
        ),
        "work_order": (
            {
                "id": latest_wo.id,
                "work_order_code": latest_wo.work_order_code,
                "status": latest_wo.status,
                "urgency": latest_wo.urgency,
                "deadline": _iso(latest_wo.deadline),
                "assigned_worker_name": (
                    latest_wo.assigned_worker.full_name if latest_wo.assigned_worker else None
                ),
                **compute_deadline_info(latest_wo.deadline, latest_wo.status),
            }
            if latest_wo
            else None
        ),
    }

    if include_reporter and issue.reporter:
        data["reporter"] = {
            "id": issue.reporter.id,
            "full_name": issue.reporter.full_name,
            "email": issue.reporter.email,
        }
    return data


def serialize_issue_detail(
    db: Session,
    issue: CivicIssue,
    include_private: bool = False,
    current_user_id: Optional[str] = None,
) -> dict:
    base = serialize_issue_summary(
        db, issue, include_reporter=include_private, current_user_id=current_user_id
    )
    latest_priority = issue.priority_assessments[0] if issue.priority_assessments else None
    latest_analysis = issue.ai_analyses[-1] if issue.ai_analyses else None

    # Duplicate relationships involving this master issue
    dup_links = (
        db.query(DuplicateRelationship)
        .filter(
            (DuplicateRelationship.master_issue_id == issue.id)
            | (DuplicateRelationship.candidate_issue_id == issue.id)
        )
        .all()
    )
    duplicate_cluster = []
    for link in dup_links:
        other_id = (
            link.candidate_issue_id
            if link.master_issue_id == issue.id
            else link.master_issue_id
        )
        other_issue = db.get(CivicIssue, other_id)
        duplicate_cluster.append(
            {
                "id": link.id,
                "master_issue_id": link.master_issue_id,
                "candidate_issue_id": link.candidate_issue_id,
                "other_complaint_code": other_issue.complaint_code if other_issue else None,
                "other_title": other_issue.title if other_issue else None,
                "distance_meters": link.distance_meters,
                "visual_similarity": link.visual_similarity,
                "category_match": link.category_match,
                "duplicate_confidence": link.duplicate_confidence,
                "decision_status": link.decision_status,
                "rationale": link.rationale,
                "created_at": _iso(link.created_at),
            }
        )

    # Supporting issues merged under this master
    merged_children = (
        db.query(CivicIssue)
        .filter(CivicIssue.master_issue_id == issue.id)
        .all()
    )

    nearby_amenities = find_nearby_amenities(db, issue.latitude, issue.longitude, radius_meters=700.0)

    base.update(
        {
            "navigation_url": build_navigation_url(issue.latitude, issue.longitude),
            "nearby_amenities": nearby_amenities,
            "evidence_items": [
                {
                    "id": ev.id,
                    "evidence_type": ev.evidence_type,
                    "image_url": ev.image_url,
                    "latitude": ev.latitude,
                    "longitude": ev.longitude,
                    "caption": ev.caption,
                    "is_stale": ev.is_stale,
                    "uploaded_at": _iso(ev.uploaded_at),
                    "latest_verified_at": _iso(ev.latest_verified_at),
                }
                for ev in issue.evidence_items
            ],
            "ai_analysis": (
                {
                    "id": latest_analysis.id,
                    "detected_category": latest_analysis.detected_category,
                    "detected_subcategory": latest_analysis.detected_subcategory,
                    "visible_problem": latest_analysis.visible_problem,
                    "estimated_severity": latest_analysis.estimated_severity,
                    "confidence_score": latest_analysis.confidence_score,
                    "generated_description": latest_analysis.generated_description,
                    "recommended_action": latest_analysis.recommended_action,
                    "adapter_name": latest_analysis.adapter_name,
                    "is_simulated": latest_analysis.is_simulated,
                    "model_disclosure": latest_analysis.model_disclosure,
                    "analyzed_at": _iso(latest_analysis.analyzed_at),
                }
                if latest_analysis
                else None
            ),
            "priority_detail": (
                {
                    "id": latest_priority.id,
                    "total_score": latest_priority.total_score,
                    "priority_level": latest_priority.priority_level,
                    "severity_score": latest_priority.severity_score,
                    "sensitive_proximity_score": latest_priority.sensitive_proximity_score,
                    "traffic_exposure_score": latest_priority.traffic_exposure_score,
                    "confirmation_count_score": latest_priority.confirmation_count_score,
                    "issue_age_score": latest_priority.issue_age_score,
                    "public_safety_score": latest_priority.public_safety_score,
                    "weights_used": latest_priority.weights_used,
                    "explanations": latest_priority.explanations,
                    "unknown_factors": latest_priority.unknown_factors,
                    "is_override": latest_priority.is_override,
                    "override_reason": latest_priority.override_reason,
                    "assessed_at": _iso(latest_priority.assessed_at),
                }
                if latest_priority
                else None
            ),
            "work_orders": [
                {
                    "id": wo.id,
                    "work_order_code": wo.work_order_code,
                    "status": wo.status,
                    "urgency": wo.urgency,
                    "required_action": wo.required_action,
                    "deadline": _iso(wo.deadline),
                    "completion_notes": wo.completion_notes,
                    "obstacle_notes": wo.obstacle_notes,
                    "authenticity_check": wo.authenticity_check,
                    "assigned_worker_id": wo.assigned_worker_id,
                    "assigned_worker_name": wo.assigned_worker.full_name if wo.assigned_worker else None,
                    "department_name": wo.department.name if wo.department else None,
                    "created_at": _iso(wo.created_at),
                    "completed_at": _iso(wo.completed_at),
                    **compute_deadline_info(wo.deadline, wo.status),
                }
                for wo in issue.work_orders
            ],
            "status_history": [
                {
                    "id": h.id,
                    "from_status": h.from_status,
                    "to_status": h.to_status,
                    "changed_by_role": h.changed_by_role,
                    "note": h.note,
                    "changed_at": _iso(h.changed_at),
                }
                for h in issue.status_history
            ],
            "duplicate_cluster": duplicate_cluster,
            "merged_child_reports": [
                {
                    "id": c.id,
                    "complaint_code": c.complaint_code,
                    "title": c.title,
                    "created_at": _iso(c.created_at),
                }
                for c in merged_children
            ],
            "feedback": [
                {
                    "id": fb.id,
                    "confirmed_resolved": fb.confirmed_resolved,
                    "rating": fb.rating,
                    "comment": fb.comment,
                    "created_at": _iso(fb.created_at),
                }
                for fb in issue.feedback_items
            ],
        }
    )
    return base


_LIFECYCLE_STAGES = [
    ("Reported", 15),
    ("Government Verified", 35),
    ("Worker Assigned", 55),
    ("In Progress", 75),
    ("Completion Evidence Submitted", 90),
    ("Resolved", 100),
]


def serialize_public_track_issue(issue: CivicIssue) -> dict:
    """Sanitized public tracking payload for QR code scans — no PII or exact coordinates."""
    latest_priority = issue.priority_assessments[0] if issue.priority_assessments else None
    latest_wo = issue.work_orders[0] if issue.work_orders else None
    before_imgs = [e for e in issue.evidence_items if e.evidence_type in ("before", "supporting")]
    after_imgs = [e for e in issue.evidence_items if e.evidence_type == "after"]

    status_to_pct = {
        "Reported": 15,
        "AI Analyzed": 20,
        "Duplicate Checked": 25,
        "Priority Assigned": 30,
        "Government Verified": 40,
        "Worker Assigned": 55,
        "In Progress": 75,
        "Completion Evidence Submitted": 90,
        "Government/Citizen Verified": 95,
        "Resolved": 100,
        "Reopened": 50,
    }
    progress_pct = status_to_pct.get(issue.status, 25)
    stage_order = {
        "Reported": 1,
        "AI Analyzed": 1,
        "Duplicate Checked": 1,
        "Priority Assigned": 1,
        "Government Verified": 2,
        "Worker Assigned": 3,
        "In Progress": 4,
        "Completion Evidence Submitted": 5,
        "Government/Citizen Verified": 5,
        "Resolved": 6,
        "Reopened": 3,
    }
    current_stage = stage_order.get(issue.status, 1)

    dl_info = compute_deadline_info(latest_wo.deadline, latest_wo.status) if latest_wo else None

    return {
        "id": issue.id,
        "complaint_code": issue.complaint_code,
        "title": issue.title,
        "description": issue.description,
        "category": issue.category,
        "subcategory": issue.subcategory,
        "severity": issue.severity,
        "status": issue.status,
        "verification_status": issue.verification_status,
        "ward": issue.ward,
        "area_summary": f"{issue.ward}, Bengaluru",
        "department": (
            {"code": issue.department.code, "name": issue.department.name}
            if issue.department
            else None
        ),
        "supporting_count": issue.supporting_count,
        "follower_count": len(issue.followers),
        "progress_percent": progress_pct,
        "lifecycle_steps": [
            {"label": label, "completed": idx <= current_stage, "active": idx == current_stage}
            for idx, (label, _) in enumerate(_LIFECYCLE_STAGES, start=1)
        ],
        "priority": (
            {
                "priority_level": latest_priority.priority_level,
                "total_score": latest_priority.total_score,
            }
            if latest_priority
            else None
        ),
        "estimated_resolution_at": _iso(issue.estimated_resolution_at),
        "created_at": _iso(issue.created_at),
        "updated_at": _iso(issue.updated_at),
        "resolved_at": _iso(issue.resolved_at),
        "before_thumbnail_url": before_imgs[0].image_url if before_imgs else None,
        "after_thumbnail_url": after_imgs[-1].image_url if after_imgs else None,
        "work_order": (
            {
                "work_order_code": latest_wo.work_order_code,
                "status": latest_wo.status,
                "deadline": _iso(latest_wo.deadline),
                **dl_info,
            }
            if latest_wo and dl_info
            else None
        ),
        "status_history": [
            {
                "id": h.id,
                "to_status": h.to_status,
                "changed_by_role": h.changed_by_role,
                "note": h.note,
                "changed_at": _iso(h.changed_at),
            }
            for h in issue.status_history
        ],
        "privacy_notice": "Public QR tracking view: exact GPS coordinates and reporter personal details are withheld.",
    }
