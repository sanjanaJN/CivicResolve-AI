from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=4, max_length=160)
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=120)
    phone: Optional[str] = None
    ward: Optional[str] = "Koramangala"


class LoginRequest(BaseModel):
    email: str
    password: str


class UserSummary(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    phone: Optional[str] = None
    ward: Optional[str] = None
    employee_code: Optional[str] = None
    zone: Optional[str] = None


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserSummary


class VerifyIssueRequest(BaseModel):
    decision: str = Field(..., pattern="^(verify|reject)$")
    note: Optional[str] = None


class PriorityOverrideRequest(BaseModel):
    priority_level: str = Field(..., pattern="^(Critical|High|Medium|Low)$")
    total_score: float = Field(..., ge=0.0, le=100.0)
    reason: str = Field(..., min_length=5, max_length=500)


class DuplicateResolutionRequest(BaseModel):
    action: str = Field(..., pattern="^(merge|distinct)$")
    note: Optional[str] = None


class AssignWorkerRequest(BaseModel):
    worker_id: str
    urgency: str = Field("High", pattern="^(Critical|High|Medium|Low)$")
    required_action: str = Field(..., min_length=5, max_length=500)
    deadline_hours: int = Field(48, ge=1, le=720)


class ReviewCompletionRequest(BaseModel):
    decision: str = Field(..., pattern="^(approve|reopen)$")
    note: Optional[str] = None


class FeedbackRequest(BaseModel):
    confirmed_resolved: bool
    rating: int = Field(..., ge=1, le=5)
    comment: Optional[str] = None


class WorkerStatusUpdateRequest(BaseModel):
    status: str = Field(..., pattern="^(Accepted|In Progress|Unable to Complete)$")
    note: Optional[str] = None
    obstacle_notes: Optional[str] = None


class WorkerAvailabilityRequest(BaseModel):
    availability_status: str = Field(..., pattern="^(available|busy|off_duty)$")


class DatasetImportRequest(BaseModel):
    dataset_name: str = Field(..., min_length=2, max_length=160)
    source_tier: str = Field(..., pattern="^(official_verified|public_sourced|demonstration)$")
    format_type: str = Field(..., pattern="^(csv|geojson)$")
    target_kind: str = Field("amenities", pattern="^(amenities|issues)$")
    source_url: Optional[str] = None
    content: str = Field(..., min_length=5)
    notes: Optional[str] = None


class OverpassFetchRequest(BaseModel):
    amenity_type: str = Field("hospital", pattern="^(school|hospital)$")
    limit: int = Field(25, ge=5, le=100)


class GenericMessage(BaseModel):
    message: str
    data: Optional[dict[str, Any]] = None


class AskCivicAIRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=500)


class TranslateRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)
    target_language: str = Field("en", pattern="^(en|kn|hi)$")
