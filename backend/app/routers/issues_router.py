from datetime import datetime, timezone
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    AIAnalysisResult,
    CivicIssue,
    Department,
    DuplicateRelationship,
    Feedback,
    IssueEvidence,
    IssueFollower,
    Notification,
    StatusHistory,
    User,
)
from app.schemas import FeedbackRequest
from app.services.ai_vision import (
    CATEGORY_DEFAULTS,
    CIVIC_CATEGORIES,
    compute_image_fingerprint,
    get_vision_analyzer,
    validate_and_save_image,
)
from app.services.auth import get_current_user, get_optional_user, require_roles
from app.services.civic_assistant import notify_issue_followers
from app.services.duplicate_detector import find_duplicate_candidates
from app.services.geo import bounding_box, find_nearby_amenities, haversine_meters, infer_bengaluru_ward
from app.services.intelligence import analyze_report_integrity
from app.services.priority_engine import calculate_priority
from app.services.serializers import (
    serialize_issue_detail,
    serialize_issue_summary,
    serialize_public_track_issue,
)

router = APIRouter(prefix="/api/issues", tags=["Civic Issues"])


@router.post("/analyze-preview")
async def analyze_issue_preview(
    image: UploadFile = File(...),
    latitude: float = Form(...),
    longitude: float = Form(...),
    category_hint: Optional[str] = Form(None),
    notes: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    raw_bytes = await image.read()
    try:
        preview_url, fp = validate_and_save_image(raw_bytes, image.filename or "upload.jpg", "previews")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    analyzer = get_vision_analyzer()
    hint = category_hint if category_hint and category_hint != "AUTO" else None
    analysis = analyzer.analyze(raw_bytes, fp, user_hint_category=hint, user_notes=notes)

    candidates = find_duplicate_candidates(
        db=db,
        latitude=latitude,
        longitude=longitude,
        category=analysis.detected_category,
        embedding=fp.embedding,
        phash=fp.phash,
    )
    nearby_amenities = find_nearby_amenities(db, latitude, longitude, radius_meters=600.0)

    return {
        "preview_image_url": preview_url,
        "ward_inferred": infer_bengaluru_ward(latitude, longitude),
        "analysis": {
            "detected_category": analysis.detected_category,
            "detected_subcategory": analysis.detected_subcategory,
            "visible_problem": analysis.visible_problem,
            "estimated_severity": analysis.estimated_severity,
            "confidence_score": analysis.confidence_score,
            "generated_description": analysis.generated_description,
            "recommended_action": analysis.recommended_action,
            "adapter_name": analysis.adapter_name,
            "is_simulated": analysis.is_simulated,
            "model_disclosure": analysis.model_disclosure,
        },
        "duplicate_candidates": candidates,
        "nearby_amenities": nearby_amenities,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_or_link_issue(
    image: UploadFile = File(...),
    latitude: float = Form(...),
    longitude: float = Form(...),
    title: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    category: Optional[str] = Form("AUTO"),
    severity_override: Optional[str] = Form(None),
    address: Optional[str] = Form(None),
    ward: Optional[str] = Form(None),
    location_corrected_manually: bool = Form(False),
    link_to_master_id: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("citizen", "admin")),
):
    raw_bytes = await image.read()
    try:
        image_url, fp = validate_and_save_image(raw_bytes, image.filename or "report.jpg", "issues")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    analyzer = get_vision_analyzer()
    hint = category if category and category != "AUTO" and category in CIVIC_CATEGORIES else None
    analysis = analyzer.analyze(raw_bytes, fp, user_hint_category=hint, user_notes=description or title)

    chosen_category = hint or analysis.detected_category
    chosen_severity = (
        severity_override
        if severity_override in ("Critical", "High", "Medium", "Low")
        else analysis.estimated_severity
    )

    # Check if linking directly to an existing master issue (Citizen confirmed duplicate)
    if link_to_master_id:
        master = db.get(CivicIssue, link_to_master_id)
        if not master:
            raise HTTPException(status_code=404, detail="Selected master issue not found.")
        now = datetime.now(timezone.utc)
        ev = IssueEvidence(
            issue_id=master.id,
            uploader_id=current_user.id,
            evidence_type="supporting",
            image_url=image_url,
            image_sha256=fp.sha256,
            image_phash=fp.phash,
            image_embedding=fp.embedding,
            latitude=latitude,
            longitude=longitude,
            caption=description or f"Supporting citizen evidence by {current_user.full_name}",
            uploaded_at=now,
        )
        db.add(ev)
        master.supporting_count = (master.supporting_count or 1) + 1
        master.latest_verified_at = now
        master.evidence_freshness_status = "Fresh"
        if current_user.citizen_profile:
            current_user.citizen_profile.verified_confirmations += 1
        db.add(
            StatusHistory(
                issue_id=master.id,
                from_status=master.status,
                to_status=master.status,
                changed_by_id=current_user.id,
                changed_by_role=current_user.role,
                note=f"Added supporting citizen evidence (total confirmations: {master.supporting_count}).",
            )
        )
        # Recompute priority with higher confirmation count
        calculate_priority(db, master)
        db.commit()
        db.refresh(master)
        return {
            "action": "linked_to_master",
            "message": f"Added as supporting confirmation to {master.complaint_code}.",
            "issue": serialize_issue_detail(db, master, include_private=True),
        }

    # Otherwise create a new issue + check duplicate candidates
    candidates = find_duplicate_candidates(
        db=db,
        latitude=latitude,
        longitude=longitude,
        category=chosen_category,
        embedding=fp.embedding,
        phash=fp.phash,
    )

    abuse_flags = analyze_report_integrity(db, current_user, fp, latitude, longitude)
    defaults = CATEGORY_DEFAULTS.get(chosen_category, CATEGORY_DEFAULTS["Other Civic Infrastructure"])
    dept = db.query(Department).filter(Department.code == defaults["department_code"]).first()

    inferred_ward = (ward or "").strip() or infer_bengaluru_ward(latitude, longitude)
    code = f"CR-BLR-{datetime.now(timezone.utc).strftime('%y%m')}-{uuid.uuid4().hex[:4].upper()}"
    now = datetime.now(timezone.utc)

    issue = CivicIssue(
        complaint_code=code,
        title=(title or "").strip() or f"{chosen_category}: {analysis.detected_subcategory}",
        description=(description or "").strip() or analysis.generated_description,
        category=chosen_category,
        subcategory=analysis.detected_subcategory,
        severity=chosen_severity,
        status="Priority Assigned",
        verification_status="Pending",
        latitude=latitude,
        longitude=longitude,
        address=(address or "").strip() or f"{inferred_ward}, Bengaluru, Karnataka",
        ward=inferred_ward,
        location_corrected_manually=location_corrected_manually,
        reporter_id=current_user.id,
        department_id=dept.id if dept else None,
        is_flagged_suspicious=len(abuse_flags) > 0,
        abuse_flags=abuse_flags,
        data_source_tier="citizen_live",
        data_source_name="Citizen Direct Report",
        retrieved_at=now,
        latest_verified_at=now,
    )
    db.add(issue)
    db.flush()

    ev = IssueEvidence(
        issue_id=issue.id,
        uploader_id=current_user.id,
        evidence_type="before",
        image_url=image_url,
        image_sha256=fp.sha256,
        image_phash=fp.phash,
        image_embedding=fp.embedding,
        latitude=latitude,
        longitude=longitude,
        caption=(description or "").strip() or "Initial citizen upload",
        uploaded_at=now,
    )
    db.add(ev)
    db.flush()

    db.add(
        AIAnalysisResult(
            issue_id=issue.id,
            evidence_id=ev.id,
            detected_category=analysis.detected_category,
            detected_subcategory=analysis.detected_subcategory,
            visible_problem=analysis.visible_problem,
            estimated_severity=analysis.estimated_severity,
            confidence_score=analysis.confidence_score,
            generated_description=analysis.generated_description,
            recommended_action=analysis.recommended_action,
            adapter_name=analysis.adapter_name,
            is_simulated=analysis.is_simulated,
            model_disclosure=analysis.model_disclosure,
            raw_signals=analysis.raw_signals,
        )
    )

    # Record duplicate relationship candidates for official review
    for cand in candidates[:3]:
        if cand["classification"] in ("likely_duplicate", "uncertain_review"):
            db.add(
                DuplicateRelationship(
                    master_issue_id=cand["master_issue_id"],
                    candidate_issue_id=issue.id,
                    distance_meters=cand["distance_meters"],
                    visual_similarity=cand["visual_similarity"],
                    category_match=cand["category_match"],
                    duplicate_confidence=cand["duplicate_confidence"],
                    decision_status="uncertain",
                    rationale=cand["rationale"],
                )
            )
        elif cand["classification"] == "nearby_distinct":
            db.add(
                DuplicateRelationship(
                    master_issue_id=cand["master_issue_id"],
                    candidate_issue_id=issue.id,
                    distance_meters=cand["distance_meters"],
                    visual_similarity=cand["visual_similarity"],
                    category_match=cand["category_match"],
                    duplicate_confidence=cand["duplicate_confidence"],
                    decision_status="distinct",
                    rationale=cand["rationale"],
                )
            )

    # Record lifecycle transitions cleanly
    db.add_all(
        [
            StatusHistory(issue_id=issue.id, from_status=None, to_status="Reported", changed_by_id=current_user.id, changed_by_role=current_user.role, note="Report submitted with photo and GPS coordinates."),
            StatusHistory(issue_id=issue.id, from_status="Reported", to_status="AI Analyzed", changed_by_role="system", note=f"Analyzed by {analysis.adapter_name} ({analysis.confidence_score*100:.0f}% confidence)."),
            StatusHistory(issue_id=issue.id, from_status="AI Analyzed", to_status="Duplicate Checked", changed_by_role="system", note=f"Evaluated {len(candidates)} nearby issue(s) using GPS + visual embeddings."),
            StatusHistory(issue_id=issue.id, from_status="Duplicate Checked", to_status="Priority Assigned", changed_by_role="system", note="Explainable priority score computed."),
        ]
    )

    if current_user.citizen_profile:
        current_user.citizen_profile.reports_submitted += 1

    calculate_priority(db, issue)

    db.add(
        Notification(
            user_id=current_user.id,
            issue_id=issue.id,
            title=f"Complaint {issue.complaint_code} Registered",
            message=f"Your {chosen_category} report in {inferred_ward} has been analyzed and prioritized.",
        )
    )

    db.commit()
    db.refresh(issue)
    return {
        "action": "created_new",
        "message": f"Report {issue.complaint_code} created successfully.",
        "issue": serialize_issue_detail(db, issue, include_private=True),
    }


@router.get("/public")
def list_public_issues(
    category: Optional[str] = None,
    ward: Optional[str] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    db: Session = Depends(get_db),
):
    """
    Public Transparency Portal feed: exposes verified/active civic issues WITHOUT any private citizen PII.
    """
    q = db.query(CivicIssue).filter(
        CivicIssue.is_master == True,  # noqa: E712
        CivicIssue.status != "Rejected",
        CivicIssue.verification_status != "Rejected",
    )
    if category:
        q = q.filter(CivicIssue.category == category)
    if ward:
        q = q.filter(CivicIssue.ward == ward)
    if status_filter:
        q = q.filter(CivicIssue.status == status_filter)

    issues = q.order_by(CivicIssue.created_at.desc()).all()
    return {
        "items": [serialize_issue_summary(db, iss, include_reporter=False) for iss in issues],
        "privacy_notice": "Reporter names, emails, and phone numbers are stripped from public transparency data.",
    }


@router.get("/nearby")
def list_nearby_issues(
    latitude: float,
    longitude: float,
    radius_meters: float = 1500.0,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    min_lat, max_lat, min_lng, max_lng = bounding_box(latitude, longitude, radius_meters)
    candidates = (
        db.query(CivicIssue)
        .filter(
            CivicIssue.is_master == True,  # noqa: E712
            CivicIssue.status != "Rejected",
            CivicIssue.latitude >= min_lat,
            CivicIssue.latitude <= max_lat,
            CivicIssue.longitude >= min_lng,
            CivicIssue.longitude <= max_lng,
        )
        .all()
    )
    results = []
    uid = current_user.id if current_user else None
    for iss in candidates:
        dist = haversine_meters(latitude, longitude, iss.latitude, iss.longitude)
        if dist <= radius_meters:
            summary = serialize_issue_summary(
                db, iss, include_reporter=False, current_user_id=uid
            )
            summary["distance_meters"] = round(dist, 1)
            results.append(summary)
    results.sort(key=lambda r: r["distance_meters"])
    return {"items": results}


@router.get("/followed")
def list_followed_issues(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    follows = (
        db.query(IssueFollower)
        .filter(IssueFollower.user_id == current_user.id)
        .order_by(IssueFollower.created_at.desc())
        .all()
    )
    items = []
    for flw in follows:
        if flw.issue and flw.issue.status != "Rejected":
            items.append(
                serialize_issue_summary(
                    db,
                    flw.issue,
                    include_reporter=(flw.issue.reporter_id == current_user.id),
                    current_user_id=current_user.id,
                )
            )
    return {"items": items}


@router.get("/track/{identifier}")
def track_public_issue(
    identifier: str,
    db: Session = Depends(get_db),
):
    """Public QR-code tracking endpoint for verified civic issues (no PII or exact coordinates)."""
    clean_id = identifier.strip()
    issue = (
        db.query(CivicIssue)
        .filter(
            (CivicIssue.id == clean_id)
            | (CivicIssue.complaint_code == clean_id.upper())
        )
        .first()
    )
    if (
        not issue
        or issue.verification_status != "Verified"
        or issue.status == "Rejected"
    ):
        raise HTTPException(
            status_code=404,
            detail="Verified civic issue not found for this tracking QR code.",
        )
    return serialize_public_track_issue(issue)


@router.get("")
def list_issues(
    category: Optional[str] = None,
    ward: Optional[str] = None,
    severity: Optional[str] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    data_source_tier: Optional[str] = None,
    flagged_only: bool = False,
    my_reports: bool = False,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    q = db.query(CivicIssue).filter(CivicIssue.is_master == True)  # noqa: E712
    if my_reports:
        if not current_user:
            raise HTTPException(status_code=401, detail="Sign in to view your reports.")
        q = q.filter(CivicIssue.reporter_id == current_user.id)
    if category:
        q = q.filter(CivicIssue.category == category)
    if ward:
        q = q.filter(CivicIssue.ward == ward)
    if severity:
        q = q.filter(CivicIssue.severity == severity)
    if status_filter:
        q = q.filter(CivicIssue.status == status_filter)
    if data_source_tier:
        q = q.filter(CivicIssue.data_source_tier == data_source_tier)
    if flagged_only:
        q = q.filter(CivicIssue.is_flagged_suspicious == True)  # noqa: E712
    if date_from:
        try:
            dt_from = datetime.fromisoformat(date_from)
            q = q.filter(CivicIssue.created_at >= dt_from)
        except ValueError:
            pass
    if date_to:
        try:
            dt_to = datetime.fromisoformat(date_to)
            q = q.filter(CivicIssue.created_at <= dt_to)
        except ValueError:
            pass

    issues = q.order_by(CivicIssue.created_at.desc()).all()
    include_reporter = bool(current_user and current_user.role == "admin")
    uid = current_user.id if current_user else None
    return {
        "items": [
            serialize_issue_summary(
                db,
                iss,
                include_reporter=include_reporter or (current_user and iss.reporter_id == current_user.id),
                current_user_id=uid,
            )
            for iss in issues
        ]
    }


@router.get("/{issue_id}")
def get_issue_detail(
    issue_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    issue = db.get(CivicIssue, issue_id)
    if not issue:
        raise HTTPException(status_code=404, detail="Civic issue not found.")
    include_private = bool(
        current_user
        and (current_user.role in ("admin", "worker") or issue.reporter_id == current_user.id)
    )
    return serialize_issue_detail(
        db,
        issue,
        include_private=include_private,
        current_user_id=current_user.id if current_user else None,
    )


@router.post("/{issue_id}/follow", status_code=status.HTTP_201_CREATED)
def follow_issue(
    issue_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("citizen", "admin")),
):
    issue = db.get(CivicIssue, issue_id)
    if not issue:
        raise HTTPException(status_code=404, detail="Civic issue not found.")
    if issue.verification_status != "Verified" or issue.status == "Rejected":
        raise HTTPException(
            status_code=400,
            detail="Only verified civic issues can be followed.",
        )

    existing = (
        db.query(IssueFollower)
        .filter(
            IssueFollower.issue_id == issue.id,
            IssueFollower.user_id == current_user.id,
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You are already following this civic issue.",
        )

    db.add(IssueFollower(issue_id=issue.id, user_id=current_user.id))
    db.commit()
    db.refresh(issue)
    return {
        "message": f"Now following {issue.complaint_code}. You will be notified of status updates.",
        "is_following": True,
        "follower_count": len(issue.followers),
    }


@router.delete("/{issue_id}/follow")
def unfollow_issue(
    issue_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("citizen", "admin")),
):
    issue = db.get(CivicIssue, issue_id)
    if not issue:
        raise HTTPException(status_code=404, detail="Civic issue not found.")
    existing = (
        db.query(IssueFollower)
        .filter(
            IssueFollower.issue_id == issue.id,
            IssueFollower.user_id == current_user.id,
        )
        .first()
    )
    if existing:
        db.delete(existing)
        db.commit()
        db.refresh(issue)
    return {
        "message": f"Unfollowed {issue.complaint_code}.",
        "is_following": False,
        "follower_count": len(issue.followers),
    }


@router.post("/{issue_id}/feedback")
def submit_citizen_feedback(
    issue_id: str,
    payload: FeedbackRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("citizen", "admin")),
):
    issue = db.get(CivicIssue, issue_id)
    if not issue:
        raise HTTPException(status_code=404, detail="Civic issue not found.")
    if issue.status not in ("Completion Evidence Submitted", "Government/Citizen Verified", "Resolved"):
        raise HTTPException(
            status_code=400,
            detail="Resolution confirmation can only be submitted once repair completion evidence is provided.",
        )

    fb = Feedback(
        issue_id=issue.id,
        citizen_id=current_user.id,
        confirmed_resolved=payload.confirmed_resolved,
        rating=payload.rating,
        comment=payload.comment,
    )
    db.add(fb)

    prev = issue.status
    now = datetime.now(timezone.utc)
    if payload.confirmed_resolved:
        issue.status = "Resolved"
        issue.resolved_at = now
        issue.latest_verified_at = now
        issue.evidence_freshness_status = "Fresh"
        note = f"Citizen confirmed resolution ({payload.rating}/5): {payload.comment or 'Verified'}"
    else:
        issue.status = "Reopened"
        issue.reopened_count += 1
        note = f"Citizen reported issue still persists ({payload.rating}/5): {payload.comment or 'Reopened'}"

    db.add(
        StatusHistory(
            issue_id=issue.id,
            from_status=prev,
            to_status=issue.status,
            changed_by_id=current_user.id,
            changed_by_role=current_user.role,
            note=note,
        )
    )

    if issue.work_orders:
        latest_wo = issue.work_orders[0]
        latest_wo.status = "Verified" if payload.confirmed_resolved else "Reopened"

    calculate_priority(db, issue)
    notify_issue_followers(
        db,
        issue,
        title=f"Followed Issue {issue.complaint_code}: {issue.status}",
        message=note,
        exclude_user_ids={current_user.id},
    )
    db.commit()
    db.refresh(issue)
    return {
        "message": "Feedback recorded.",
        "issue": serialize_issue_detail(db, issue, include_private=True),
    }


@router.post("/{issue_id}/refresh-evidence")
async def refresh_issue_evidence(
    issue_id: str,
    image: UploadFile = File(...),
    latitude: Optional[float] = Form(None),
    longitude: Optional[float] = Form(None),
    caption: Optional[str] = Form("Additional photographic evidence"),
    evidence_type: str = Form("supporting"),
    run_ai_analysis: bool = Form(True),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("citizen", "admin")),
):
    issue = db.get(CivicIssue, issue_id)
    if not issue:
        raise HTTPException(status_code=404, detail="Civic issue not found.")

    raw_bytes = await image.read()
    try:
        image_url, fp = validate_and_save_image(raw_bytes, image.filename or "refresh.jpg", "issues")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    safe_type = evidence_type if evidence_type in ("supporting", "verification") else "supporting"
    ev_lat = latitude if latitude is not None else issue.latitude
    ev_lng = longitude if longitude is not None else issue.longitude

    now = datetime.now(timezone.utc)
    ev = IssueEvidence(
        issue_id=issue.id,
        uploader_id=current_user.id,
        evidence_type=safe_type,
        image_url=image_url,
        image_sha256=fp.sha256,
        image_phash=fp.phash,
        image_embedding=fp.embedding,
        latitude=ev_lat,
        longitude=ev_lng,
        caption=(caption or "").strip() or "Additional photographic evidence",
        is_stale=False,
        uploaded_at=now,
        latest_verified_at=now,
    )
    db.add(ev)
    db.flush()

    if run_ai_analysis:
        analyzer = get_vision_analyzer()
        analysis = analyzer.analyze(
            raw_bytes,
            fp,
            user_hint_category=issue.category,
            user_notes=caption or issue.description,
        )
        db.add(
            AIAnalysisResult(
                issue_id=issue.id,
                evidence_id=ev.id,
                detected_category=analysis.detected_category,
                detected_subcategory=analysis.detected_subcategory,
                visible_problem=analysis.visible_problem,
                estimated_severity=analysis.estimated_severity,
                confidence_score=analysis.confidence_score,
                generated_description=analysis.generated_description,
                recommended_action=analysis.recommended_action,
                adapter_name=analysis.adapter_name,
                is_simulated=analysis.is_simulated,
                model_disclosure=analysis.model_disclosure,
                raw_signals=analysis.raw_signals,
            )
        )

    issue.evidence_freshness_status = "Fresh"
    issue.latest_verified_at = now
    db.add(
        StatusHistory(
            issue_id=issue.id,
            from_status=issue.status,
            to_status=issue.status,
            changed_by_id=current_user.id,
            changed_by_role=current_user.role,
            note="New photographic evidence added and analyzed.",
        )
    )
    notify_issue_followers(
        db,
        issue,
        title=f"New Photo Added ({issue.complaint_code})",
        message="Additional photographic evidence was uploaded and analyzed.",
        exclude_user_ids={current_user.id},
    )
    db.commit()
    db.refresh(issue)
    return {
        "message": "Photo added and AI analysis updated.",
        "issue": serialize_issue_detail(
            db, issue, include_private=True, current_user_id=current_user.id
        ),
    }
