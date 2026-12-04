from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    IssueEvidence,
    Notification,
    StatusHistory,
    User,
    WorkOrder,
)
from app.schemas import WorkerAvailabilityRequest, WorkerStatusUpdateRequest
from app.services.ai_vision import validate_and_save_image
from app.services.auth import require_roles
from app.services.civic_assistant import compute_deadline_info, notify_issue_followers
from app.services.geo import build_navigation_url
from app.services.intelligence import check_resolution_authenticity
from app.services.serializers import serialize_issue_detail

router = APIRouter(prefix="/api/worker", tags=["Field Worker"])


@router.get("/work-orders")
def list_worker_orders(
    db: Session = Depends(get_db),
    worker: User = Depends(require_roles("worker", "admin")),
):
    q = db.query(WorkOrder)
    if worker.role == "worker":
        q = q.filter(WorkOrder.assigned_worker_id == worker.id)
    orders = q.order_by(WorkOrder.created_at.desc()).all()

    items = []
    for wo in orders:
        issue = wo.issue
        if not issue:
            continue
        pri = issue.priority_assessments[0] if issue.priority_assessments else None
        before_ev = [e for e in issue.evidence_items if e.evidence_type in ("before", "supporting")]
        after_ev = [e for e in issue.evidence_items if e.evidence_type == "after"]
        items.append(
            {
                "id": wo.id,
                "work_order_code": wo.work_order_code,
                "status": wo.status,
                "urgency": wo.urgency,
                "required_action": wo.required_action,
                "deadline": (
                    wo.deadline.replace(tzinfo=timezone.utc).isoformat()
                    if wo.deadline and wo.deadline.tzinfo is None
                    else (wo.deadline.isoformat() if wo.deadline else None)
                ),
                **compute_deadline_info(wo.deadline, wo.status),
                "completion_notes": wo.completion_notes,
                "obstacle_notes": wo.obstacle_notes,
                "authenticity_check": wo.authenticity_check,
                "created_at": wo.created_at.isoformat() if wo.created_at else None,
                "completed_at": wo.completed_at.isoformat() if wo.completed_at else None,
                "issue": {
                    "id": issue.id,
                    "complaint_code": issue.complaint_code,
                    "title": issue.title,
                    "description": issue.description,
                    "category": issue.category,
                    "severity": issue.severity,
                    "status": issue.status,
                    "latitude": issue.latitude,
                    "longitude": issue.longitude,
                    "address": issue.address,
                    "ward": issue.ward,
                    "navigation_url": build_navigation_url(issue.latitude, issue.longitude),
                    "priority_score": pri.total_score if pri else None,
                    "priority_level": pri.priority_level if pri else None,
                    "before_images": [e.image_url for e in before_ev],
                    "after_images": [e.image_url for e in after_ev],
                },
            }
        )
    return {"items": items}


@router.post("/work-orders/{wo_id}/status")
def update_work_order_status(
    wo_id: str,
    payload: WorkerStatusUpdateRequest,
    db: Session = Depends(get_db),
    worker: User = Depends(require_roles("worker", "admin")),
):
    wo = db.get(WorkOrder, wo_id)
    if not wo:
        raise HTTPException(status_code=404, detail="Work order not found.")
    if worker.role == "worker" and wo.assigned_worker_id != worker.id:
        raise HTTPException(status_code=403, detail="Work order is not assigned to you.")

    issue = wo.issue
    prev_issue_status = issue.status
    wo.status = payload.status
    if payload.obstacle_notes:
        wo.obstacle_notes = payload.obstacle_notes

    if payload.status == "Accepted":
        for asn in wo.assignments:
            if asn.worker_id == worker.id and not asn.accepted_at:
                asn.accepted_at = datetime.now(timezone.utc)
        issue.status = "Worker Assigned"
        note = payload.note or f"Worker {worker.full_name} accepted {wo.work_order_code}."
    elif payload.status == "In Progress":
        issue.status = "In Progress"
        note = payload.note or f"Work started on site by {worker.full_name}."
    else:
        # Unable to Complete
        if not payload.obstacle_notes:
            raise HTTPException(
                status_code=400,
                detail="Please specify obstacle or missing resource details when marking Unable to Complete.",
            )
        note = f"Worker reported obstacle: {payload.obstacle_notes}"

    db.add(
        StatusHistory(
            issue_id=issue.id,
            from_status=prev_issue_status,
            to_status=issue.status,
            changed_by_id=worker.id,
            changed_by_role=worker.role,
            note=note,
        )
    )
    if issue.reporter_id:
        db.add(
            Notification(
                user_id=issue.reporter_id,
                issue_id=issue.id,
                title=f"Update on {issue.complaint_code}",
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
    return {"message": f"Work order updated to {wo.status}.", "work_order_status": wo.status}


@router.post("/work-orders/{wo_id}/complete")
async def submit_completion_evidence(
    wo_id: str,
    image: UploadFile = File(...),
    completion_notes: str = Form(...),
    latitude: Optional[float] = Form(None),
    longitude: Optional[float] = Form(None),
    db: Session = Depends(get_db),
    worker: User = Depends(require_roles("worker", "admin")),
):
    """
    Strictly enforces completion photograph + notes before moving to
    'Completion Evidence Submitted'. Workers CANNOT mark issues directly 'Resolved'.
    """
    wo = db.get(WorkOrder, wo_id)
    if not wo:
        raise HTTPException(status_code=404, detail="Work order not found.")
    if worker.role == "worker" and wo.assigned_worker_id != worker.id:
        raise HTTPException(status_code=403, detail="Work order is not assigned to you.")
    if len(completion_notes.strip()) < 5:
        raise HTTPException(status_code=400, detail="Completion notes (min 5 chars) are required.")

    raw_bytes = await image.read()
    try:
        after_url, after_fp = validate_and_save_image(raw_bytes, image.filename or "after.jpg", "completions")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    issue = wo.issue
    before_ev = next(
        (e for e in issue.evidence_items if e.evidence_type == "before"),
        issue.evidence_items[0] if issue.evidence_items else None,
    )
    authenticity = check_resolution_authenticity(before_ev, after_fp)

    now = datetime.now(timezone.utc)
    db.add(
        IssueEvidence(
            issue_id=issue.id,
            uploader_id=worker.id,
            evidence_type="after",
            image_url=after_url,
            image_sha256=after_fp.sha256,
            image_phash=after_fp.phash,
            image_embedding=after_fp.embedding,
            latitude=latitude if latitude is not None else issue.latitude,
            longitude=longitude if longitude is not None else issue.longitude,
            caption=completion_notes.strip(),
            uploaded_at=now,
        )
    )

    prev_status = issue.status
    wo.status = "Completed"
    wo.completion_notes = completion_notes.strip()
    wo.authenticity_check = authenticity
    wo.completed_at = now

    if worker.worker_profile:
        worker.worker_profile.completed_count += 1
        worker.worker_profile.availability_status = "available"

    issue.status = "Completion Evidence Submitted"
    db.add(
        StatusHistory(
            issue_id=issue.id,
            from_status=prev_status,
            to_status="Completion Evidence Submitted",
            changed_by_id=worker.id,
            changed_by_role=worker.role,
            note=f"Completion photo uploaded by {worker.full_name}. Authenticity: {authenticity['summary']}",
        )
    )

    if issue.reporter_id:
        db.add(
            Notification(
                user_id=issue.reporter_id,
                issue_id=issue.id,
                title=f"Repair Completed — Please Verify ({issue.complaint_code})",
                message="Field crew uploaded completion evidence. Please inspect and confirm resolution.",
            )
        )
    notify_issue_followers(
        db,
        issue,
        title=f"Followed Issue {issue.complaint_code}: Repair Evidence Submitted",
        message="Field crew uploaded repair completion evidence for verification.",
        exclude_user_ids={issue.reporter_id} if issue.reporter_id else None,
    )

    db.commit()
    db.refresh(issue)
    return {
        "message": "Completion evidence submitted for official/citizen verification.",
        "authenticity_check": authenticity,
        "issue": serialize_issue_detail(db, issue, include_private=True),
    }


@router.patch("/availability")
def update_availability(
    payload: WorkerAvailabilityRequest,
    db: Session = Depends(get_db),
    worker: User = Depends(require_roles("worker")),
):
    if not worker.worker_profile:
        raise HTTPException(status_code=404, detail="Worker profile not found.")
    worker.worker_profile.availability_status = payload.availability_status
    db.commit()
    return {"availability_status": worker.worker_profile.availability_status}
