import hashlib
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.security import (
    TOKEN_LIFETIME_SECONDS,
    create_access_token,
    hash_password,
    verify_password,
)
from app.core.security import Principal, require_admin
from app.db.database import get_db
from app.models.auth_user import AuthUser, StaffInvite
from app.models.court_access_request import CourtAccessRequest
from app.schemas.auth import (
    InviteCompletion,
    LoginRequest,
    LoginResponse,
)
from app.services.audit import record_audit
from app.services.notifications import send_email

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=LoginResponse)
def login(credentials: LoginRequest, db: Session = Depends(get_db)):
    email = str(credentials.email).strip().lower()
    user = (
        db.query(AuthUser)
        .filter(func.lower(AuthUser.email) == email)
        .first()
    )
    if (
        user is None
        or not user.is_active
        or not verify_password(credentials.password, user.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if user.role == "court_staff":
        access_request = db.get(CourtAccessRequest, user.access_request_id)
        if access_request is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This staff account is not linked to a court registration. Contact an administrator.",
            )
        if access_request.status == "pending":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your court registration is awaiting administrator approval.",
            )
        if access_request.status == "rejected":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your court registration was not approved. Contact an administrator.",
            )
        if access_request.status != "approved":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Court staff access is not approved.",
            )
    return LoginResponse(
        access_token=create_access_token(user),
        expires_in=TOKEN_LIFETIME_SECONDS,
        role=user.role,
    )


@router.post("/complete-staff-invite", status_code=status.HTTP_201_CREATED)
def complete_staff_invite(
    completion: InviteCompletion,
    db: Session = Depends(get_db),
):
    digest = hashlib.sha256(completion.token.encode("utf-8")).hexdigest()
    invite = (
        db.query(StaffInvite)
        .filter(StaffInvite.token_digest == digest)
        .with_for_update()
        .first()
    )
    now = datetime.utcnow()
    if (
        invite is None
        or invite.used_at is not None
        or invite.expires_at <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invitation is invalid or expired.",
        )

    access_request = db.get(CourtAccessRequest, invite.access_request_id)
    if access_request is None or access_request.status != "approved":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="An approved court registration is required.",
        )
    existing = (
        db.query(AuthUser)
        .filter(
            (AuthUser.email == access_request.email)
            | (AuthUser.access_request_id == access_request.id)
        )
        .first()
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account already exists for this registration.",
        )

    user = AuthUser(
        email=access_request.email.lower(),
        password_hash=hash_password(completion.password),
        role="court_staff",
        access_request_id=access_request.id,
    )
    invite.used_at = now
    db.add(user)
    db.flush()
    record_audit(
        db,
        actor_id=user.id,
        action="staff_invite_completed",
        record_type="auth_user",
        record_id=user.id,
        details={"access_request_id": access_request.id},
    )
    db.commit()
    return {"message": "Court staff account created. You may now sign in."}


def create_invite_token(db: Session, access_request: CourtAccessRequest) -> str:
    token = secrets.token_urlsafe(32)
    invite = StaffInvite(
        access_request_id=access_request.id,
        token_digest=hashlib.sha256(token.encode("utf-8")).hexdigest(),
        expires_at=datetime.utcnow() + timedelta(hours=24),
    )
    db.add(invite)
    return token


@router.post("/admin/access-requests/{request_id}/invite")
def issue_staff_invite(
    request_id: int,
    db: Session = Depends(get_db),
    _admin: Principal = Depends(require_admin),
):
    access_request = db.get(CourtAccessRequest, request_id)
    if access_request is None:
        raise HTTPException(status_code=404, detail="Court access request not found.")
    if access_request.status != "approved":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only approved registrations can receive an invitation.",
        )
    if (
        db.query(AuthUser)
        .filter(AuthUser.access_request_id == access_request.id)
        .first()
        is not None
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account already exists for this registration.",
        )

    token = create_invite_token(db, access_request)
    record_audit(
        db,
        actor_id=_admin.user.id,
        action="staff_invite_issued",
        record_type="court_access_request",
        record_id=access_request.id,
    )
    db.commit()
    email_sent = send_email(
        recipient=access_request.email,
        subject="NyayaMarga court staff account invitation",
        body=(
            "Your court staff registration has been approved.\n\n"
            "Use the following one-time invitation token to set your password. "
            "It expires in 24 hours:\n\n"
            f"{token}\n"
        ),
    )
    if email_sent:
        return {"message": "Invitation sent to the registered email address."}
    return {
        "message": (
            "Email delivery is not configured; share this one-time token "
            "securely with the approved requester."
        ),
        "invitation_token": token,
        "expires_in_seconds": 86400,
    }
