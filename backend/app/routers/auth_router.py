from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import CitizenProfile, User
from app.schemas import AuthResponse, LoginRequest, RegisterRequest
from app.services.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.services.serializers import serialize_user

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register_citizen(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        phone=payload.phone,
        role="citizen",
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.flush()
    db.add(CitizenProfile(user_id=user.id, ward=payload.ward or "Koramangala"))
    db.commit()
    db.refresh(user)

    token = create_access_token(user)
    return AuthResponse(access_token=token, user=serialize_user(user))


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated.",
        )
    token = create_access_token(user)
    return AuthResponse(access_token=token, user=serialize_user(user))


@router.get("/me")
def get_me(current_user: User = Depends(get_current_user)):
    return serialize_user(current_user)


@router.get("/demo-accounts")
def list_demo_accounts():
    """
    Transparent hackathon evaluation credentials for testing all 3 role-based dashboards.
    """
    return {
        "note": "Demonstration accounts for evaluating Citizen, Government Admin, and Field Worker roles.",
        "accounts": [
            {"role": "citizen", "label": "Citizen (Ananya Rao)", "email": "ananya.citizen@civicresolve.in", "password": "Citizen@123"},
            {"role": "citizen", "label": "Citizen (Rohan Deshmukh)", "email": "rohan.blr@civicresolve.in", "password": "Citizen@123"},
            {"role": "admin", "label": "BBMP Government Official", "email": "admin.bbmp@civicresolve.in", "password": "Admin@123"},
            {"role": "worker", "label": "Field Worker (Ramesh - Roads)", "email": "ramesh.roads@civicresolve.in", "password": "Worker@123"},
            {"role": "worker", "label": "Field Worker (Karthik - Electrical)", "email": "karthik.elec@civicresolve.in", "password": "Worker@123"},
            {"role": "worker", "label": "Field Worker (Suresh - Stormwater)", "email": "suresh.drain@civicresolve.in", "password": "Worker@123"},
        ],
    }
