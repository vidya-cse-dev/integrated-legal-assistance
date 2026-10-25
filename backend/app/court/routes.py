
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.database import get_db
from app.models.auth_user import AuthUser
from app.models.court_access_request import CourtAccessRequest
from app.schemas.court_access import (
    CourtAccessRequestCreate,
    CourtAccessRequestResponse,
)
from app.services.notifications import send_admin_email
from app.services.audit import record_audit

router = APIRouter(prefix="/court", tags=["Court"])


@router.post(
    "/access-requests",
    response_model=CourtAccessRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_access_request(
    request: CourtAccessRequestCreate,
    db: Session = Depends(get_db),
):
    email = str(request.email).strip().lower()
    existing_request = (
        db.query(CourtAccessRequest)
        .filter(func.lower(CourtAccessRequest.email) == email)
        .with_for_update()
        .first()
    )
    existing_user = (
        db.query(AuthUser)
        .filter(func.lower(AuthUser.email) == email)
        .with_for_update()
        .first()
    )
    if existing_request is not None or existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "A registration already exists or this email cannot be used. "
                "If you already submitted a request, contact an administrator."
            ),
        )

    access_request = CourtAccessRequest(
        court_name=request.court_name,
        court_type=request.court_type,
        designation=request.designation,
        email=email,
        contact_person=request.contact_person,
        address=request.address,
    )

    db.add(access_request)
    try:
        db.flush()
        staff_user = AuthUser(
            email=email,
            password_hash=hash_password(request.password),
            role="court_staff",
            access_request_id=access_request.id,
        )
        db.add(staff_user)
        db.flush()
        record_audit(
            db,
            actor_id=None,
            action="court_registration_submitted",
            record_type="court_access_request",
            record_id=access_request.id,
        )
        db.commit()
        db.refresh(access_request)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "A registration already exists or this email cannot be used. "
                "If you already submitted a request, contact an administrator."
            ),
        ) from exc

    send_admin_email(
        subject=f"New court staff registration request #{access_request.id}",
        body=(
            "A new court staff registration request needs your review.\n\n"
            f"Request ID: {access_request.id}\n"
            f"Court: {access_request.court_name}\n"
            f"Court type: {access_request.court_type}\n"
            f"Contact person: {access_request.contact_person}\n"
            f"Designation: {access_request.designation}\n"
            f"Email: {access_request.email}\n"
            "Status: Pending approval\n\n"
            "Open the NyayaMarga Admin Dashboard to review this request."
        ),
    )

    return CourtAccessRequestResponse.model_validate(access_request).model_copy(
        update={"has_account": True}
    )
