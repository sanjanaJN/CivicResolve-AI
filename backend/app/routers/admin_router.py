import csv
from datetime import datetime, timedelta, timezone
import io
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    CivicIssue,
    DatasetSource,
    Department,
    DuplicateRelationship,
    Notification,
    PriorityAssessment,
    StatusHistory,
    User,
    WorkOrder,
    WorkerAssignment,
)
from app.schemas import (
    AskCivicAIRequest,
    AssignWorkerRequest,
    DatasetImportRequest,
    DuplicateResolutionRequest,
    OverpassFetchRequest,
    PriorityOverrideRequest,
    ReviewCompletionRequest,
    VerifyIssueRequest,
)
from app.services.auth import require_roles
from app.services.civic_assistant import (
    answer_civic_ai_question,
    compute_daily_pulse,
    compute_deadline_info,
    notify_issue_followers,
)
from app.services.dataset_ingest import fetch_overpass_bengaluru, import_dataset
from app.services.intelligence import recommend_workers_for_issue
from app.services.priority_engine import calculate_priority
from app.services.serializers import serialize_issue_detail

router = APIRouter(prefix="/api/admin", tags=["Government Admin"])


@router.get("/overview")
def admin_overview(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
):
    issues = db.query(CivicIssue).filter(CivicIssue.is_master == True).all()  # noqa: E712
    critical = 0
    high = 0
    pending_verification = 0
    assigned = 0
    resolved = 0
    stale = 0
    flagged = 0

    for iss in issues:
        pri = iss.priority_assessments[0].priority_level if iss.priority_assessments else "Medium"
        if pri == "Critical" and iss.status not in ("Resolved", "Rejected"):
            critical += 1
        if pri in ("Critical", "High") and iss.status not in ("Resolved", "Rejected"):
            high += 1
        if iss.verification_status == "Pending" and iss.status not in ("Resolved", "Rejected"):
            pending_verification += 1
        if iss.status in ("Worker Assigned", "In Progress", "Completion Evidence Submitted"):
            assigned += 1
        if iss.status == "Resolved":
            resolved += 1
        if iss.evidence_freshness_status in ("Potentially Stale", "Re-verification Requested"):
            stale += 1
        if iss.is_flagged_suspicious:
            flagged += 1

    uncertain_dups = (
        db.query(DuplicateRelationship)
        .filter(DuplicateRelationship.decision_status == "uncertain")
        .count()
    )

    return {
        "total_issues": len(issues),
        "critical_issues": critical,
        "pending_verification": pending_verification,
        "high_priority_issues": high,
        "assigned_tasks": assigned,
        "resolved_issues": resolved,
        "stale_evidence_count": stale,
        "flagged_suspicious_count": flagged,
        "uncertain_duplicates_count": uncertain_dups,
    }


@router.get("/analytics")
def admin_analytics(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
):
    issues = db.query(CivicIssue).filter(CivicIssue.is_master == True).all()  # noqa: E712
    by_category: dict[str, int] = {}
    by_ward: dict[str, dict] = {}
    by_severity: dict[str, int] = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0}

    for iss in issues:
        by_category[iss.category] = by_category.get(iss.category, 0) + 1
        w = by_ward.setdefault(iss.ward, {"ward": iss.ward, "total": 0, "unresolved": 0, "resolved": 0})
        w["total"] += 1
        if iss.status == "Resolved":
            w["resolved"] += 1
        elif iss.status != "Rejected":
            w["unresolved"] += 1
        by_severity[iss.severity] = by_severity.get(iss.severity, 0) + 1

    # Department performance
    depts = db.query(Department).all()
    dept_perf = []
    for dept in depts:
        d_issues = [i for i in issues if i.department_id == dept.id]
        resolved_d = [i for i in d_issues if i.status == "Resolved" and i.resolved_at]
        reopened_d = sum(i.reopened_count for i in d_issues)
        pending_d = len([i for i in d_issues if i.status not in ("Resolved", "Rejected")])
        avg_hours = None
        if resolved_d:
            hrs = []
            for r in resolved_d:
                c_at = r.created_at if r.created_at.tzinfo else r.created_at.replace(tzinfo=timezone.utc)
                r_at = r.resolved_at if r.resolved_at.tzinfo else r.resolved_at.replace(tzinfo=timezone.utc)
                hrs.append(max(0.5, (r_at - c_at).total_seconds() / 3600.0))
            avg_hours = round(sum(hrs) / len(hrs), 1)
        completion_rate = round((len(resolved_d) / len(d_issues)) * 100.0, 1) if d_issues else 0.0
        dept_perf.append(
            {
                "department_code": dept.code,
                "department_name": dept.name,
                "total_issues": len(d_issues),
                "pending_workload": pending_d,
                "resolved_count": len(resolved_d),
                "reopened_count": reopened_d,
                "completion_rate_pct": completion_rate,
                "avg_resolution_hours": avg_hours,
            }
        )

    return {
        "by_category": [{"category": k, "count": v} for k, v in sorted(by_category.items(), key=lambda x: -x[1])],
        "by_ward": sorted(by_ward.values(), key=lambda x: -x["total"]),
        "by_severity": [{"severity": k, "count": v} for k, v in by_severity.items()],
        "department_performance": dept_perf,
    }


@router.get("/export-csv")
def export_issues_csv(
    category: Optional[str] = None,
    ward: Optional[str] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
):
    q = db.query(CivicIssue).filter(CivicIssue.is_master == True)  # noqa: E712
    if category:
        q = q.filter(CivicIssue.category == category)
    if ward:
        q = q.filter(CivicIssue.ward == ward)
    if status:
        q = q.filter(CivicIssue.status == status)

    rows = q.order_by(CivicIssue.created_at.desc()).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Complaint ID",
            "Title",
            "Category",
            "Severity",
            "Priority Level",
            "Priority Score",
            "Status",
            "Verification",
            "Ward",
            "Latitude",
            "Longitude",
            "Confirmations",
            "Reopened Count",
            "Data Source Tier",
            "Created At",
        ]
    )
    for r in rows:
        pri = r.priority_assessments[0] if r.priority_assessments else None
        writer.writerow(
            [
                r.complaint_code,
                r.title,
                r.category,
                r.severity,
                pri.priority_level if pri else "",
                pri.total_score if pri else "",
                r.status,
                r.verification_status,
                r.ward,
                r.latitude,
                r.longitude,
                r.supporting_count,
                r.reopened_count,
                r.data_source_tier,
                r.created_at.isoformat() if r.created_at else "",
            ]
        )

    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=civicresolve_bengaluru_reports.csv"},
    )


@router.post("/issues/{issue_id}/verify")
def verify_or_reject_issue(
    issue_id: str,
    payload: VerifyIssueRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    issue = db.get(CivicIssue, issue_id)
    if not issue:
        raise HTTPException(status_code=404, detail="Issue not found.")

    prev = issue.status
    now = datetime.now(timezone.utc)
    if payload.decision == "verify":
        issue.verification_status = "Verified"
        issue.status = "Government Verified"
        issue.is_flagged_suspicious = False
        issue.latest_verified_at = now
        issue.evidence_freshness_status = "Fresh"
        note = payload.note or "Verified by Government Official."
    else:
        issue.verification_status = "Rejected"
        issue.status = "Rejected"
        note = payload.note or "Rejected after official inspection."

    db.add(
        StatusHistory(
            issue_id=issue.id,
            from_status=prev,
            to_status=issue.status,
            changed_by_id=admin.id,
            changed_by_role="admin",
            note=note,
        )
    )
    if issue.reporter_id:
        db.add(
            Notification(
                user_id=issue.reporter_id,
                issue_id=issue.id,
                title=f"Report {issue.complaint_code}: {issue.status}",
                message=note,
            )
        )
    notify_issue_followers(
        db,
        issue,
        title=f"Followed Issue {issue.complaint_code}: {issue.status}",
        message=note,
        exclude_user_ids={issue.reporter_id} if issue.reporter_id else None,
    )
    db.commit()
    db.refresh(issue)
    return {"message": f"Issue {payload.decision}d.", "issue": serialize_issue_detail(db, issue, include_private=True)}


@router.post("/issues/{issue_id}/override-priority")
def override_priority(
    issue_id: str,
    payload: PriorityOverrideRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    issue = db.get(CivicIssue, issue_id)
    if not issue:
        raise HTTPException(status_code=404, detail="Issue not found.")

    latest = issue.priority_assessments[0] if issue.priority_assessments else None
    assessment = PriorityAssessment(
        issue_id=issue.id,
        total_score=payload.total_score,
        priority_level=payload.priority_level,
        severity_score=latest.severity_score if latest else 70.0,
        sensitive_proximity_score=latest.sensitive_proximity_score if latest else None,
        traffic_exposure_score=latest.traffic_exposure_score if latest else 50.0,
        confirmation_count_score=latest.confirmation_count_score if latest else 20.0,
        issue_age_score=latest.issue_age_score if latest else 20.0,
        public_safety_score=latest.public_safety_score if latest else 60.0,
        weights_used=latest.weights_used if latest else {},
        explanations=(latest.explanations if latest else [])
        + [f"Official Override by {admin.full_name}: {payload.reason}"],
        unknown_factors=latest.unknown_factors if latest else [],
        is_override=True,
        override_reason=payload.reason,
        assessed_by_id=admin.id,
    )
    db.add(assessment)
    db.add(
        StatusHistory(
            issue_id=issue.id,
            from_status=issue.status,
            to_status=issue.status,
            changed_by_id=admin.id,
            changed_by_role="admin",
            note=f"Priority overridden to {payload.priority_level} ({payload.total_score}): {payload.reason}",
        )
    )
    db.commit()
    db.refresh(issue)
    return {"message": "Priority updated.", "issue": serialize_issue_detail(db, issue, include_private=True)}


@router.get("/issues/{issue_id}/recommended-workers")
def get_recommended_workers(
    issue_id: str,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
):
    issue = db.get(CivicIssue, issue_id)
    if not issue:
        raise HTTPException(status_code=404, detail="Issue not found.")
    return {"workers": recommend_workers_for_issue(db, issue)}


@router.post("/issues/{issue_id}/assign")
def assign_worker(
    issue_id: str,
    payload: AssignWorkerRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    issue = db.get(CivicIssue, issue_id)
    if not issue:
        raise HTTPException(status_code=404, detail="Issue not found.")
    worker = db.get(User, payload.worker_id)
    if not worker or worker.role != "worker":
        raise HTTPException(status_code=400, detail="Valid field worker user_id required.")

    recs = recommend_workers_for_issue(db, issue)
    rec_match = next((r for r in recs if r["worker_id"] == worker.id), None)

    now = datetime.now(timezone.utc)
    deadline = now + timedelta(hours=payload.deadline_hours)
    wo_code = f"WO-BLR-{uuid.uuid4().hex[:5].upper()}"
    wo = WorkOrder(
        work_order_code=wo_code,
        issue_id=issue.id,
        department_id=issue.department_id or (worker.worker_profile.department_id if worker.worker_profile else None),
        assigned_worker_id=worker.id,
        created_by_id=admin.id,
        urgency=payload.urgency,
        required_action=payload.required_action,
        status="Assigned",
        deadline=deadline,
    )
    db.add(wo)
    db.flush()

    db.add(
        WorkerAssignment(
            work_order_id=wo.id,
            worker_id=worker.id,
            assigned_by_id=admin.id,
            recommendation_score=rec_match["recommendation_score"] if rec_match else None,
            recommendation_reason=rec_match["reason"] if rec_match else "Manual assignment",
        )
    )

    prev = issue.status
    issue.verification_status = "Verified"
    issue.status = "Worker Assigned"
    issue.estimated_resolution_at = deadline

    db.add(
        StatusHistory(
            issue_id=issue.id,
            from_status=prev,
            to_status="Worker Assigned",
            changed_by_id=admin.id,
            changed_by_role="admin",
            note=f"Work order {wo_code} assigned to {worker.full_name} (Deadline: {payload.deadline_hours}h).",
        )
    )
    db.add(
        Notification(
            user_id=worker.id,
            issue_id=issue.id,
            title=f"New Assignment {wo_code}",
            message=f"{payload.urgency} task at {issue.ward}: {payload.required_action}",
        )
    )
    if issue.reporter_id:
        db.add(
            Notification(
                user_id=issue.reporter_id,
                issue_id=issue.id,
                title=f"Field Crew Assigned ({issue.complaint_code})",
                message=f"Assigned to {worker.full_name}; target resolution within {payload.deadline_hours}h.",
            )
        )
    notify_issue_followers(
        db,
        issue,
        title=f"Followed Issue {issue.complaint_code}: Worker Assigned",
        message=f"Field crew ({worker.full_name}) assigned; target deadline {payload.deadline_hours}h.",
        exclude_user_ids={issue.reporter_id} if issue.reporter_id else None,
    )
    db.commit()
    db.refresh(issue)
    return {"message": f"Assigned {wo_code} to {worker.full_name}.", "issue": serialize_issue_detail(db, issue, include_private=True)}


@router.post("/issues/{issue_id}/review-completion")
def review_completion(
    issue_id: str,
    payload: ReviewCompletionRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    issue = db.get(CivicIssue, issue_id)
    if not issue:
        raise HTTPException(status_code=404, detail="Issue not found.")

    prev = issue.status
    now = datetime.now(timezone.utc)
    if payload.decision == "approve":
        issue.status = "Resolved"
        issue.resolved_at = now
        issue.latest_verified_at = now
        issue.evidence_freshness_status = "Fresh"
        note = payload.note or "Official verified before/after photographs and approved resolution."
        if issue.work_orders:
            issue.work_orders[0].status = "Verified"
    else:
        issue.status = "Reopened"
        issue.reopened_count += 1
        note = payload.note or "Resolution evidence insufficient; complaint reopened."
        if issue.work_orders:
            issue.work_orders[0].status = "Reopened"
        calculate_priority(db, issue)

    db.add(
        StatusHistory(
            issue_id=issue.id,
            from_status=prev,
            to_status=issue.status,
            changed_by_id=admin.id,
            changed_by_role="admin",
            note=note,
        )
    )
    if issue.reporter_id:
        db.add(
            Notification(
                user_id=issue.reporter_id,
                issue_id=issue.id,
                title=f"Complaint {issue.complaint_code}: {issue.status}",
                message=note,
            )
        )
    notify_issue_followers(
        db,
        issue,
        title=f"Followed Issue {issue.complaint_code}: {issue.status}",
        message=note,
        exclude_user_ids={issue.reporter_id} if issue.reporter_id else None,
    )
    db.commit()
    db.refresh(issue)
    return {"message": f"Completion review: {issue.status}.", "issue": serialize_issue_detail(db, issue, include_private=True)}


@router.post("/issues/{issue_id}/request-verification")
def request_fresh_verification(
    issue_id: str,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    issue = db.get(CivicIssue, issue_id)
    if not issue:
        raise HTTPException(status_code=404, detail="Issue not found.")
    issue.evidence_freshness_status = "Re-verification Requested"
    db.add(
        StatusHistory(
            issue_id=issue.id,
            from_status=issue.status,
            to_status=issue.status,
            changed_by_id=admin.id,
            changed_by_role="admin",
            note="Official requested fresh photographic confirmation due to evidence age.",
        )
    )
    if issue.reporter_id:
        db.add(
            Notification(
                user_id=issue.reporter_id,
                issue_id=issue.id,
                title=f"Fresh Photo Requested ({issue.complaint_code})",
                message="Please upload a current photograph to confirm whether this issue still persists.",
            )
        )
    db.commit()
    db.refresh(issue)
    return {"message": "Fresh verification requested.", "issue": serialize_issue_detail(db, issue, include_private=True)}


@router.post("/duplicates/{dup_id}/resolve")
def resolve_duplicate_link(
    dup_id: str,
    payload: DuplicateResolutionRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    dup = db.get(DuplicateRelationship, dup_id)
    if not dup:
        raise HTTPException(status_code=404, detail="Duplicate relationship not found.")

    now = datetime.now(timezone.utc)
    master = db.get(CivicIssue, dup.master_issue_id)
    candidate = db.get(CivicIssue, dup.candidate_issue_id)
    if not master or not candidate:
        raise HTTPException(status_code=404, detail="Referenced issues not found.")

    dup.reviewed_by_id = admin.id
    dup.reviewed_at = now

    if payload.action == "merge":
        dup.decision_status = "merged"
        candidate.is_master = False
        candidate.master_issue_id = master.id
        candidate.status = "Merged into Master"
        for ev in candidate.evidence_items:
            ev.issue_id = master.id
            ev.evidence_type = "supporting"
        master.supporting_count = (master.supporting_count or 1) + (candidate.supporting_count or 1)
        calculate_priority(db, master)
        db.add(
            StatusHistory(
                issue_id=master.id,
                from_status=master.status,
                to_status=master.status,
                changed_by_id=admin.id,
                changed_by_role="admin",
                note=f"Merged duplicate complaint {candidate.complaint_code} into {master.complaint_code}. {payload.note or ''}".strip(),
            )
        )
    else:
        dup.decision_status = "distinct"
        dup.rationale = f"{dup.rationale} | Official marked distinct: {payload.note or 'Separate physical issue'}"

    db.commit()
    return {"message": f"Duplicate link marked as {dup.decision_status}."}


@router.get("/recurring-hotspots")
def get_recurring_hotspots(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
):
    recurring = (
        db.query(CivicIssue)
        .filter((CivicIssue.reopened_count > 0) | (CivicIssue.previous_incident_id != None))  # noqa: E711
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "complaint_code": r.complaint_code,
                "title": r.title,
                "category": r.category,
                "ward": r.ward,
                "reopened_count": r.reopened_count,
                "status": r.status,
                "latitude": r.latitude,
                "longitude": r.longitude,
            }
            for r in recurring
        ]
    }


@router.get("/datasets")
def list_datasets(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
):
    rows = db.query(DatasetSource).order_by(DatasetSource.retrieved_at.desc()).all()
    return {
        "items": [
            {
                "id": d.id,
                "name": d.name,
                "source_tier": d.source_tier,
                "format_type": d.format_type,
                "source_url": d.source_url,
                "record_count": d.record_count,
                "notes": d.notes,
                "retrieved_at": d.retrieved_at.isoformat() if d.retrieved_at else None,
            }
            for d in rows
        ]
    }


@router.post("/datasets/import")
def import_dataset_endpoint(
    payload: DatasetImportRequest,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
):
    try:
        res = import_dataset(
            db=db,
            dataset_name=payload.dataset_name,
            source_tier=payload.source_tier,
            format_type=payload.format_type,
            target_kind=payload.target_kind,
            content=payload.content,
            source_url=payload.source_url,
            notes=payload.notes,
        )
        return res
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/datasets/fetch-overpass")
def fetch_overpass_endpoint(
    payload: OverpassFetchRequest,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
):
    try:
        return fetch_overpass_bengaluru(db, amenity_type=payload.amenity_type, limit=payload.limit)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/ask-ai")
def ask_civic_ai_endpoint(
    payload: AskCivicAIRequest,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
):
    return answer_civic_ai_question(db, payload.question)


@router.get("/daily-pulse")
def daily_pulse_endpoint(
    date: Optional[str] = None,
    ward: Optional[str] = None,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
):
    return compute_daily_pulse(db, target_date_str=date, ward=ward)


@router.get("/deadline-alerts")
def deadline_alerts_endpoint(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
):
    orders = (
        db.query(WorkOrder)
        .filter(WorkOrder.status.notin_(["Completed", "Verified"]))
        .all()
    )
    alerts = []
    overdue_count = 0
    approaching_count = 0
    for wo in orders:
        if not wo.deadline or not wo.issue:
            continue
        dl_info = compute_deadline_info(wo.deadline, wo.status)
        if dl_info["is_overdue"]:
            overdue_count += 1
        elif dl_info["is_approaching"]:
            approaching_count += 1
        alerts.append(
            {
                "work_order_id": wo.id,
                "work_order_code": wo.work_order_code,
                "work_order_status": wo.status,
                "urgency": wo.urgency,
                "deadline": (
                    wo.deadline.replace(tzinfo=timezone.utc).isoformat()
                    if wo.deadline.tzinfo is None
                    else wo.deadline.isoformat()
                ),
                "issue_id": wo.issue.id,
                "complaint_code": wo.issue.complaint_code,
                "title": wo.issue.title,
                "ward": wo.issue.ward,
                "assigned_worker_name": wo.assigned_worker.full_name if wo.assigned_worker else None,
                **dl_info,
            }
        )
    alerts.sort(
        key=lambda a: (
            0 if a["is_overdue"] else (1 if a["is_approaching"] else 2),
            a["remaining_seconds"] if a["remaining_seconds"] is not None else 10**9,
        )
    )
    return {
        "overdue_count": overdue_count,
        "approaching_count": approaching_count,
        "items": alerts,
    }
