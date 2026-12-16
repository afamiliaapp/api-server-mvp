from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from app.services import auth_service, otp_service
from app.core.security import hash_password
from app.models.user import User
from app.models.otp import OTP

from app.database.deps import get_db, get_current_user
from app.schemas.user import UserResponse
from app.schemas.auth import (
    LoginRequest,
    SocialLoginRequest,
    SignUpRequest,
    FamilyInfoRequest,
    VerifyOTPRequest,
    ForgotPasswordRequest,
    VerifyResetOTPRequest,
    ResetPasswordRequest
)

from app.models.family import FamilySpace, FamilyMember

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

router = APIRouter()


# -------------------------
# EMAIL LOGIN
# -------------------------

@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):

    result = auth_service.login_user(
        db,
        payload.email,
        payload.password
    )

    if not result:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    return result


# -------------------------
# SOCIAL LOGIN
# -------------------------

@router.post("/social-login")
def social_login(payload: SocialLoginRequest, db: Session = Depends(get_db)):

    return {
        "message": "Social login",
        "provider": payload.provider
    }


# -------------------------
# SIGNUP STEP 1
# -------------------------

@router.post("/signup")
def signup(payload: SignUpRequest, db: Session = Depends(get_db)):

    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email is already registered"
        )

    user = auth_service.create_user(db, payload)

    otp_code = otp_service.create_otp(db, payload.email)

    return {
        "message": "User created. OTP sent.",
        "user_id": user.id,
        "otp_debug": otp_code
    }


# -------------------------
# SIGNUP STEP 2
# -------------------------

@router.post("/signup/family")
def signup_family(payload: FamilyInfoRequest, db: Session = Depends(get_db)):

    # Create family space
    priorities_str = ",".join(payload.priorities) if payload.priorities else None
    family_space = FamilySpace(
        name=payload.family_space_name,
        family_size=payload.family_size,
        priorities=priorities_str
    )
    db.add(family_space)
    db.commit()
    db.refresh(family_space)

    # Link user to this space as a member
    member = FamilyMember(
        user_id=payload.user_id,
        space_id=family_space.id,
        role="manager"
    )
    db.add(member)
    db.commit()

    return {
        "message": "Family space created and member added",
        "family_space_id": family_space.id,
        "family_space_name": family_space.name
    }


# -------------------------
# VERIFY OTP
# -------------------------

@router.post("/verify-otp")
def verify_otp(payload: VerifyOTPRequest, db: Session = Depends(get_db)):

    valid = otp_service.verify_otp(
        db,
        payload.email,
        payload.otp
    )

    if not valid:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP")

    return {"message": "OTP verified"}


# -------------------------
# FORGOT PASSWORD STEP 1
# -------------------------

@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):

    user = db.query(User).filter(User.email == payload.email).first()
    otp_code = otp_service.create_otp(db, payload.email) if user else None

    return {
        "message": "Password reset OTP sent",
        "email": payload.email,
        "otp_debug": otp_code
    }


# -------------------------
# VERIFY RESET OTP
# -------------------------

@router.post("/verify-reset-otp")
def verify_reset_otp(payload: VerifyResetOTPRequest, db: Session = Depends(get_db)):

    valid = otp_service.verify_otp(db, payload.email, payload.otp)
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OTP"
        )

    return {
        "message": "OTP verified"
    }


# -------------------------
# RESET PASSWORD
# -------------------------

@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):

    user = db.query(User).filter(User.email == payload.email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )

    if len(payload.new_password) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 6 characters"
        )

    cutoff = datetime.utcnow() - timedelta(minutes=15)
    verified_otp = (
        db.query(OTP)
        .filter(
            OTP.email == payload.email,
            OTP.is_used == True,
            OTP.created_at >= cutoff,
        )
        .order_by(OTP.created_at.desc())
        .first()
    )
    if not verified_otp:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset OTP has not been verified"
        )

    user.password_hash = hash_password(payload.new_password)
    db.commit()

    return {
        "message": "Password updated"
    }


@router.get("/me", response_model=UserResponse)
def get_me(current_user: UserResponse = Depends(get_current_user)):

    return current_user