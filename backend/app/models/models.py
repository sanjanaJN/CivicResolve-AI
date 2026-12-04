from datetime import datetime, timezone
from typing import Optional
import uuid

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str = "") -> str:
    uid = uuid.uuid4().hex[:12].upper()
    return f"{prefix}{uid}" if prefix else uid


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: new_id("USR-"))
    email: Mapped[str] = mapped_column(String(160), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    role: Mapped[str] = mapped_column(String(24), index=True, nullable=False)  # citizen | admin | worker
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    citizen_profile: Mapped[Optional["CitizenProfile"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    worker_profile: Mapped[Optional["WorkerProfile"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class Department(Base):
    __tablename__ = "departments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: new_id("DEPT-"))
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    categories_handled: Mapped[list] = mapped_column(JSON, default=list)
    sla_hours_default: Mapped[int] = mapped_column(Integer, default=72)
    contact_email: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)


class CitizenProfile(Base):
    __tablename__ = "citizen_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: new_id("CIT-"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    ward: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    city: Mapped[str] = mapped_column(String(80), default="Bengaluru")
    trust_score: Mapped[float] = mapped_column(Float, default=80.0)
    reports_submitted: Mapped[int] = mapped_column(Integer, default=0)
    verified_confirmations: Mapped[int] = mapped_column(Integer, default=0)

    user: Mapped["User"] = relationship(back_populates="citizen_profile")


class WorkerProfile(Base):
    __tablename__ = "worker_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: new_id("WRK-"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    department_id: Mapped[Optional[str]] = mapped_column(ForeignKey("departments.id"), nullable=True)
    employee_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    skills: Mapped[list] = mapped_column(JSON, default=list)
    zone: Mapped[str] = mapped_column(String(80), default="Bengaluru Central")
    availability_status: Mapped[str] = mapped_column(String(24), default="available")  # available | busy | off_duty
    current_lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    current_lng: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    completed_count: Mapped[int] = mapped_column(Integer, default=0)
    avg_rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    user: Mapped["User"] = relationship(back_populates="worker_profile")
    department: Mapped[Optional["Department"]] = relationship()


class CivicIssue(Base):
    __tablename__ = "civic_issues"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: new_id("ISS-"))
    complaint_code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    subcategory: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    severity: Mapped[str] = mapped_column(String(24), default="Medium")  # Critical | High | Medium | Low
    status: Mapped[str] = mapped_column(String(40), index=True, default="Reported")
    # Lifecycle: Reported -> AI Analyzed -> Duplicate Checked -> Priority Assigned ->
    # Government Verified -> Worker Assigned -> In Progress -> Completion Evidence Submitted ->
    # Government/Citizen Verified -> Resolved (or Rejected / Reopened)

    latitude: Mapped[float] = mapped_column(Float, index=True, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, index=True, nullable=False)
    address: Mapped[str] = mapped_column(String(240), default="Bengaluru, Karnataka")
    ward: Mapped[str] = mapped_column(String(80), default="Unknown Ward")
    location_corrected_manually: Mapped[bool] = mapped_column(Boolean, default=False)

    reporter_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    department_id: Mapped[Optional[str]] = mapped_column(ForeignKey("departments.id"), nullable=True)
    master_issue_id: Mapped[Optional[str]] = mapped_column(ForeignKey("civic_issues.id"), nullable=True)
    is_master: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    supporting_count: Mapped[int] = mapped_column(Integer, default=1)
    reopened_count: Mapped[int] = mapped_column(Integer, default=0)
    previous_incident_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)

    # Freshness & Abuse
    evidence_freshness_status: Mapped[str] = mapped_column(String(32), default="Fresh")  # Fresh | Potentially Stale | Re-verification Requested
    latest_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_flagged_suspicious: Mapped[bool] = mapped_column(Boolean, default=False)
    abuse_flags: Mapped[list] = mapped_column(JSON, default=list)
    verification_status: Mapped[str] = mapped_column(String(32), default="Pending")  # Pending | Verified | Rejected

    # Data provenance separation
    data_source_tier: Mapped[str] = mapped_column(
        String(32), default="citizen_live"
    )  # citizen_live | official_verified | public_sourced | demonstration
    data_source_name: Mapped[str] = mapped_column(String(120), default="Citizen Direct Upload")
    retrieved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    estimated_resolution_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    reporter: Mapped[Optional["User"]] = relationship(foreign_keys=[reporter_id])
    department: Mapped[Optional["Department"]] = relationship()
    evidence_items: Mapped[list["IssueEvidence"]] = relationship(
        back_populates="issue", cascade="all, delete-orphan", order_by="IssueEvidence.uploaded_at"
    )
    ai_analyses: Mapped[list["AIAnalysisResult"]] = relationship(
        back_populates="issue", cascade="all, delete-orphan"
    )
    priority_assessments: Mapped[list["PriorityAssessment"]] = relationship(
        back_populates="issue", cascade="all, delete-orphan", order_by="PriorityAssessment.assessed_at.desc()"
    )
    work_orders: Mapped[list["WorkOrder"]] = relationship(
        back_populates="issue", cascade="all, delete-orphan", order_by="WorkOrder.created_at.desc()"
    )
    status_history: Mapped[list["StatusHistory"]] = relationship(
        back_populates="issue", cascade="all, delete-orphan", order_by="StatusHistory.changed_at"
    )
    feedback_items: Mapped[list["Feedback"]] = relationship(
        back_populates="issue", cascade="all, delete-orphan"
    )
    followers: Mapped[list["IssueFollower"]] = relationship(
        back_populates="issue", cascade="all, delete-orphan"
    )


class IssueEvidence(Base):
    __tablename__ = "issue_evidence"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: new_id("EVD-"))
    issue_id: Mapped[str] = mapped_column(ForeignKey("civic_issues.id", ondelete="CASCADE"), index=True)
    uploader_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    evidence_type: Mapped[str] = mapped_column(String(24), default="before")  # before | supporting | after | verification
    image_url: Mapped[str] = mapped_column(String(300), nullable=False)
    image_sha256: Mapped[Optional[str]] = mapped_column(String(64), index=True, nullable=True)
    image_phash: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    image_embedding: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    caption: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_stale: Mapped[bool] = mapped_column(Boolean, default=False)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    latest_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    issue: Mapped["CivicIssue"] = relationship(back_populates="evidence_items")


class AIAnalysisResult(Base):
    __tablename__ = "ai_analysis_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: new_id("AIA-"))
    issue_id: Mapped[str] = mapped_column(ForeignKey("civic_issues.id", ondelete="CASCADE"), index=True)
    evidence_id: Mapped[Optional[str]] = mapped_column(ForeignKey("issue_evidence.id"), nullable=True)
    detected_category: Mapped[str] = mapped_column(String(48), nullable=False)
    detected_subcategory: Mapped[str] = mapped_column(String(64), nullable=False)
    visible_problem: Mapped[str] = mapped_column(String(180), nullable=False)
    estimated_severity: Mapped[str] = mapped_column(String(24), nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    generated_description: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    adapter_name: Mapped[str] = mapped_column(String(64), nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    model_disclosure: Mapped[str] = mapped_column(Text, nullable=False)
    raw_signals: Mapped[dict] = mapped_column(JSON, default=dict)
    analyzed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    issue: Mapped["CivicIssue"] = relationship(back_populates="ai_analyses")


class DuplicateRelationship(Base):
    __tablename__ = "duplicate_relationships"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: new_id("DUP-"))
    master_issue_id: Mapped[str] = mapped_column(ForeignKey("civic_issues.id", ondelete="CASCADE"), index=True)
    candidate_issue_id: Mapped[str] = mapped_column(ForeignKey("civic_issues.id", ondelete="CASCADE"), index=True)
    distance_meters: Mapped[float] = mapped_column(Float, nullable=False)
    visual_similarity: Mapped[float] = mapped_column(Float, nullable=False)
    category_match: Mapped[bool] = mapped_column(Boolean, nullable=False)
    duplicate_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    decision_status: Mapped[str] = mapped_column(String(32), default="uncertain")  # auto_linked | merged | uncertain | distinct
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    reviewed_by_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class PriorityAssessment(Base):
    __tablename__ = "priority_assessments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: new_id("PRI-"))
    issue_id: Mapped[str] = mapped_column(ForeignKey("civic_issues.id", ondelete="CASCADE"), index=True)
    total_score: Mapped[float] = mapped_column(Float, nullable=False)
    priority_level: Mapped[str] = mapped_column(String(24), nullable=False)  # Critical | High | Medium | Low
    severity_score: Mapped[float] = mapped_column(Float, nullable=False)
    sensitive_proximity_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    traffic_exposure_score: Mapped[float] = mapped_column(Float, nullable=False)
    confirmation_count_score: Mapped[float] = mapped_column(Float, nullable=False)
    issue_age_score: Mapped[float] = mapped_column(Float, nullable=False)
    public_safety_score: Mapped[float] = mapped_column(Float, nullable=False)
    weights_used: Mapped[dict] = mapped_column(JSON, default=dict)
    explanations: Mapped[list] = mapped_column(JSON, default=list)
    unknown_factors: Mapped[list] = mapped_column(JSON, default=list)
    is_override: Mapped[bool] = mapped_column(Boolean, default=False)
    override_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    assessed_by_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    issue: Mapped["CivicIssue"] = relationship(back_populates="priority_assessments")


class WorkOrder(Base):
    __tablename__ = "work_orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: new_id("WRKORD-"))
    work_order_code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    issue_id: Mapped[str] = mapped_column(ForeignKey("civic_issues.id", ondelete="CASCADE"), index=True)
    department_id: Mapped[Optional[str]] = mapped_column(ForeignKey("departments.id"), nullable=True)
    assigned_worker_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_by_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    urgency: Mapped[str] = mapped_column(String(24), default="High")
    required_action: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="Assigned")
    # Assigned | Accepted | In Progress | Completed | Unable to Complete | Verified | Reopened
    deadline: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completion_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    obstacle_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    authenticity_check: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    issue: Mapped["CivicIssue"] = relationship(back_populates="work_orders")
    assigned_worker: Mapped[Optional["User"]] = relationship(foreign_keys=[assigned_worker_id])
    department: Mapped[Optional["Department"]] = relationship()
    assignments: Mapped[list["WorkerAssignment"]] = relationship(
        back_populates="work_order", cascade="all, delete-orphan"
    )


class WorkerAssignment(Base):
    __tablename__ = "worker_assignments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: new_id("ASN-"))
    work_order_id: Mapped[str] = mapped_column(ForeignKey("work_orders.id", ondelete="CASCADE"), index=True)
    worker_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    assigned_by_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    recommendation_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    recommendation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    work_order: Mapped["WorkOrder"] = relationship(back_populates="assignments")


class StatusHistory(Base):
    __tablename__ = "status_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: new_id("HIS-"))
    issue_id: Mapped[str] = mapped_column(ForeignKey("civic_issues.id", ondelete="CASCADE"), index=True)
    from_status: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    to_status: Mapped[str] = mapped_column(String(40), nullable=False)
    changed_by_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    changed_by_role: Mapped[str] = mapped_column(String(24), default="system")
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    issue: Mapped["CivicIssue"] = relationship(back_populates="status_history")


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: new_id("NTF-"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    issue_id: Mapped[Optional[str]] = mapped_column(ForeignKey("civic_issues.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Feedback(Base):
    __tablename__ = "feedback"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: new_id("FBK-"))
    issue_id: Mapped[str] = mapped_column(ForeignKey("civic_issues.id", ondelete="CASCADE"), index=True)
    citizen_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    confirmed_resolved: Mapped[bool] = mapped_column(Boolean, nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)  # 1-5
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    issue: Mapped["CivicIssue"] = relationship(back_populates="feedback_items")


class GeographicReferenceData(Base):
    __tablename__ = "geographic_reference_data"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: new_id("GEO-"))
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    amenity_type: Mapped[str] = mapped_column(String(48), index=True, nullable=False)  # school | hospital | transit | arterial_road
    latitude: Mapped[float] = mapped_column(Float, index=True, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, index=True, nullable=False)
    ward: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    road_importance: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)  # primary | secondary | residential
    source_tier: Mapped[str] = mapped_column(String(32), default="public_sourced")  # official_verified | public_sourced | demonstration
    source_name: Mapped[str] = mapped_column(String(160), default="OpenStreetMap / Bengaluru Public Reference")
    source_url: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DatasetSource(Base):
    __tablename__ = "dataset_sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: new_id("SRC-"))
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_tier: Mapped[str] = mapped_column(String(32), nullable=False)  # official_verified | public_sourced | demonstration
    format_type: Mapped[str] = mapped_column(String(24), nullable=False)  # csv | geojson | overpass
    source_url: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    record_count: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class IssueFollower(Base):
    __tablename__ = "issue_followers"
    __table_args__ = (UniqueConstraint("issue_id", "user_id", name="uq_issue_follower"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: new_id("FLW-"))
    issue_id: Mapped[str] = mapped_column(ForeignKey("civic_issues.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    issue: Mapped["CivicIssue"] = relationship(back_populates="followers")
    user: Mapped["User"] = relationship()
