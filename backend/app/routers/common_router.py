from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Department, GeographicReferenceData, Notification, User
from app.schemas import TranslateRequest
from app.services.ai_vision import CIVIC_CATEGORIES
from app.services.auth import get_current_user
from app.services.civic_assistant import translate_civic_text

router = APIRouter(prefix="/api", tags=["Common & Geo"])


@router.get("/health")
def health():
    return {"status": "ok", "service": "CivicResolve AI Backend"}


@router.get("/categories")
def list_categories():
    return {"categories": CIVIC_CATEGORIES}


@router.get("/departments")
def list_departments(db: Session = Depends(get_db)):
    depts = db.query(Department).order_by(Department.name).all()
    return {
        "items": [
            {
                "id": d.id,
                "code": d.code,
                "name": d.name,
                "categories_handled": d.categories_handled,
                "sla_hours_default": d.sla_hours_default,
            }
            for d in depts
        ]
    }


@router.get("/geo/amenities")
def list_amenities(db: Session = Depends(get_db)):
    rows = db.query(GeographicReferenceData).all()
    return {
        "items": [
            {
                "id": r.id,
                "name": r.name,
                "amenity_type": r.amenity_type,
                "latitude": r.latitude,
                "longitude": r.longitude,
                "ward": r.ward,
                "road_importance": r.road_importance,
                "source_tier": r.source_tier,
                "source_name": r.source_name,
                "retrieved_at": r.retrieved_at.isoformat() if r.retrieved_at else None,
            }
            for r in rows
        ]
    }


@router.get("/notifications")
def list_notifications(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(40)
        .all()
    )
    return {
        "items": [
            {
                "id": n.id,
                "issue_id": n.issue_id,
                "title": n.title,
                "message": n.message,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in rows
        ],
        "unread_count": sum(1 for n in rows if not n.is_read),
    }


@router.post("/notifications/{notif_id}/read")
def mark_notification_read(
    notif_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    notif = db.get(Notification, notif_id)
    if not notif or notif.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Notification not found.")
    notif.is_read = True
    db.commit()
    return {"ok": True}


@router.post("/translate")
def translate_text_endpoint(payload: TranslateRequest):
    return translate_civic_text(payload.text, payload.target_language)


@router.post("/notifications/read-all")
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id, Notification.is_read == False)  # noqa: E712
        .update({"is_read": True})
    )
    db.commit()
    return {"ok": True}


@router.post("/translate")
def translate_text_endpoint(payload: TranslateRequest):
    return translate_civic_text(payload.text, payload.target_language)
