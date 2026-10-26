from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import (
    Principal,
    get_current_principal,
    require_admin,
    require_lawyer,
    require_public_user,
)
from app.db.database import get_db
from app.models.legal_workflow import (
    Appointment,
    AvailabilitySlot,
    ConsultationMessage,
    ConsultationRequest,
    LawyerProfile,
    LegalQuery,
    UserNotification,
    UserProfile,
)
from app.models.auth_user import AuthUser
from app.services.legal_workflow import (
    add_notification,
    appointment_payload,
    request_payload,
    require_lawyer_profile,
    slot_is_booked,
    utc_now,
)

router = APIRouter(prefix="/api/v1", tags=["Legal workflow"])
admin_router = APIRouter(prefix="/admin/lawyers", tags=["Lawyer profiles"])


class RequestCreate(BaseModel):
    lawyer_id: int = Field(gt=0)
    legal_query_id: int | None = Field(default=None, gt=0)
    subject: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=5000)


class RequestDecision(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")


class AvailabilityCreate(BaseModel):
    starts_at: datetime
    ends_at: datetime
    mode: str = Field(pattern="^(online|in_person)$")


class AppointmentCreate(BaseModel):
    request_id: int = Field(gt=0)
    slot_id: int = Field(gt=0)
    mode: str = Field(pattern="^(online|in_person)$")


class AppointmentDecision(BaseModel):
    action: str = Field(pattern="^(confirm|reject|propose|cancel)$")
    proposed_slot_id: int | None = Field(default=None, gt=0)


class MessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class LawyerVerification(BaseModel):
    verified: bool


class LawyerProfileUpdate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    specialization: str = Field(min_length=2, max_length=100)
    experience_years: int = Field(ge=0, le=80)
    city: str | None = Field(default=None, max_length=150)
    languages: str = Field(default="", max_length=255)
    consultation_fee: float | None = Field(default=None, ge=0, le=1000000)
    biography: str | None = Field(default=None, max_length=5000)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise HTTPException(
            status_code=422,
            detail="Appointment times must include a timezone offset.",
        )
    return value.astimezone(timezone.utc).replace(tzinfo=None)


@router.post("/consultations", status_code=status.HTTP_201_CREATED)
def create_consultation_request(
    data: RequestCreate,
    principal: Principal = Depends(require_public_user),
    db: Session = Depends(get_db),
):
    user_profile = (
        db.query(UserProfile)
        .filter(UserProfile.user_id == principal.user.id)
        .with_for_update()
        .first()
    )
    if user_profile is None:
        raise HTTPException(status_code=409, detail="User profile is not initialized.")

    lawyer = (
        db.query(LawyerProfile)
        .filter(
            LawyerProfile.id == data.lawyer_id,
            LawyerProfile.is_active.is_(True),
        )
        .first()
    )
    if lawyer is None:
        raise HTTPException(status_code=404, detail="Active lawyer not found.")

    if data.legal_query_id is not None:
        query = (
            db.query(LegalQuery)
            .filter(
                LegalQuery.id == data.legal_query_id,
                LegalQuery.user_id == principal.user.id,
            )
            .first()
        )
        if query is None:
            raise HTTPException(status_code=404, detail="Legal query not found.")

    duplicate_query = db.query(ConsultationRequest).filter(
        ConsultationRequest.user_id == principal.user.id,
        ConsultationRequest.lawyer_id == lawyer.id,
        ConsultationRequest.status.in_(("pending", "approved")),
    )
    if data.legal_query_id is not None:
        duplicate_query = duplicate_query.filter(
            ConsultationRequest.legal_query_id == data.legal_query_id
        )
    else:
        duplicate_query = duplicate_query.filter(
            ConsultationRequest.legal_query_id.is_(None),
            ConsultationRequest.subject == data.subject.strip(),
        )
    if duplicate_query.first() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active request already exists for this lawyer and query.",
        )

    request = ConsultationRequest(
        user_id=principal.user.id,
        lawyer_id=lawyer.id,
        legal_query_id=data.legal_query_id,
        subject=data.subject.strip(),
        description=data.description.strip(),
        status="pending",
    )
    db.add(request)
    db.flush()
    add_notification(
        db,
        lawyer.user_id,
        "consultation_request",
        request.id,
        "A new consultation request is awaiting review.",
    )
    db.commit()
    db.refresh(request)
    return request_payload(db, request)


@router.get("/consultations/my")
def list_my_consultation_requests(
    principal: Principal = Depends(require_public_user),
    db: Session = Depends(get_db),
):
    requests = (
        db.query(ConsultationRequest)
        .filter(ConsultationRequest.user_id == principal.user.id)
        .order_by(ConsultationRequest.created_at.desc(), ConsultationRequest.id.desc())
        .all()
    )
    return {
        "count": len(requests),
        "requests": [request_payload(db, request) for request in requests],
    }


@router.get("/lawyer/requests")
def list_lawyer_requests(
    principal: Principal = Depends(require_lawyer),
    db: Session = Depends(get_db),
):
    lawyer = require_lawyer_profile(db, principal.user.id)
    requests = (
        db.query(ConsultationRequest)
        .filter(ConsultationRequest.lawyer_id == lawyer.id)
        .order_by(ConsultationRequest.created_at.desc(), ConsultationRequest.id.desc())
        .all()
    )
    return {"requests": [request_payload(db, item, include_requester=True) for item in requests]}


@router.get("/lawyer/profile")
def get_lawyer_profile(
    principal: Principal = Depends(require_lawyer),
    db: Session = Depends(get_db),
):
    profile = require_lawyer_profile(db, principal.user.id)
    return {
        "id": profile.id,
        "full_name": profile.full_name,
        "specialization": profile.specialization,
        "experience_years": profile.experience_years,
        "city": profile.city,
        "languages": profile.languages,
        "consultation_fee": profile.consultation_fee,
        "biography": profile.biography,
        "is_verified": profile.is_verified,
    }


@router.patch("/lawyer/profile")
def update_lawyer_profile(
    data: LawyerProfileUpdate,
    principal: Principal = Depends(require_lawyer),
    db: Session = Depends(get_db),
):
    profile = require_lawyer_profile(db, principal.user.id)
    profile.full_name = data.full_name.strip()
    profile.specialization = data.specialization.strip()
    profile.experience_years = data.experience_years
    profile.city = data.city.strip() if data.city else None
    profile.languages = data.languages.strip()
    profile.consultation_fee = data.consultation_fee
    profile.biography = data.biography.strip() if data.biography else None
    db.commit()
    db.refresh(profile)
    return {
        "id": profile.id,
        "full_name": profile.full_name,
        "specialization": profile.specialization,
        "experience_years": profile.experience_years,
        "city": profile.city,
        "languages": profile.languages,
        "consultation_fee": profile.consultation_fee,
        "biography": profile.biography,
        "is_verified": profile.is_verified,
    }


@router.patch("/lawyer/requests/{request_id}/decision")
def decide_consultation_request(
    request_id: int,
    data: RequestDecision,
    principal: Principal = Depends(require_lawyer),
    db: Session = Depends(get_db),
):
    lawyer = require_lawyer_profile(db, principal.user.id)
    request = (
        db.query(ConsultationRequest)
        .filter(ConsultationRequest.id == request_id)
        .with_for_update()
        .first()
    )
    if request is None or request.lawyer_id != lawyer.id:
        raise HTTPException(status_code=404, detail="Consultation request not found.")
    if request.status != "pending":
        raise HTTPException(status_code=409, detail="Request is no longer pending.")

    request.status = data.decision
    request.decided_at = utc_now()
    add_notification(
        db,
        request.user_id,
        "consultation_decision",
        request.id,
        f"Your consultation request was {data.decision}.",
    )
    db.commit()
    db.refresh(request)
    return request_payload(db, request)


@router.get("/lawyers/{lawyer_id}/availability")
def list_lawyer_availability(
    lawyer_id: int,
    principal: Principal = Depends(require_public_user),
    db: Session = Depends(get_db),
):
    del principal
    lawyer = db.get(LawyerProfile, lawyer_id)
    if lawyer is None or not lawyer.is_active:
        raise HTTPException(status_code=404, detail="Active lawyer not found.")
    slots = (
        db.query(AvailabilitySlot)
        .filter(
            AvailabilitySlot.lawyer_id == lawyer.id,
            AvailabilitySlot.is_active.is_(True),
            AvailabilitySlot.starts_at > utc_now(),
        )
        .order_by(AvailabilitySlot.starts_at)
        .all()
    )
    return {
        "slots": [
            {
                "id": slot.id,
                "starts_at": slot.starts_at.isoformat() + "Z",
                "ends_at": slot.ends_at.isoformat() + "Z",
                "mode": slot.mode,
            }
            for slot in slots
            if not slot_is_booked(db, slot.id)
        ]
    }


@router.post("/lawyer/availability", status_code=status.HTTP_201_CREATED)
def create_availability_slot(
    data: AvailabilityCreate,
    principal: Principal = Depends(require_lawyer),
    db: Session = Depends(get_db),
):
    lawyer = require_lawyer_profile(db, principal.user.id)
    starts_at = _as_utc(data.starts_at)
    ends_at = _as_utc(data.ends_at)
    now = utc_now()
    if starts_at <= now or ends_at <= starts_at:
        raise HTTPException(status_code=422, detail="Availability must be a future time range.")
    overlap = (
        db.query(AvailabilitySlot)
        .filter(
            AvailabilitySlot.lawyer_id == lawyer.id,
            AvailabilitySlot.is_active.is_(True),
            AvailabilitySlot.starts_at < ends_at,
            AvailabilitySlot.ends_at > starts_at,
        )
        .with_for_update()
        .first()
    )
    if overlap is not None:
        raise HTTPException(status_code=409, detail="Availability slots cannot overlap.")
    slot = AvailabilitySlot(
        lawyer_id=lawyer.id,
        starts_at=starts_at,
        ends_at=ends_at,
        mode=data.mode,
    )
    db.add(slot)
    db.commit()
    db.refresh(slot)
    return {
        "id": slot.id,
        "starts_at": slot.starts_at.isoformat() + "Z",
        "ends_at": slot.ends_at.isoformat() + "Z",
        "mode": slot.mode,
    }


@router.get("/lawyer/availability")
def list_my_availability(
    principal: Principal = Depends(require_lawyer),
    db: Session = Depends(get_db),
):
    lawyer = require_lawyer_profile(db, principal.user.id)
    slots = (
        db.query(AvailabilitySlot)
        .filter(
            AvailabilitySlot.lawyer_id == lawyer.id,
            AvailabilitySlot.is_active.is_(True),
            AvailabilitySlot.starts_at > utc_now(),
        )
        .order_by(AvailabilitySlot.starts_at)
        .all()
    )
    return {
        "slots": [
            {
                "id": slot.id,
                "starts_at": slot.starts_at.isoformat() + "Z",
                "ends_at": slot.ends_at.isoformat() + "Z",
                "mode": slot.mode,
                "is_booked": slot_is_booked(db, slot.id),
            }
            for slot in slots
        ]
    }


@router.delete("/lawyer/availability/{slot_id}")
def deactivate_availability_slot(
    slot_id: int,
    principal: Principal = Depends(require_lawyer),
    db: Session = Depends(get_db),
):
    lawyer = require_lawyer_profile(db, principal.user.id)
    slot = (
        db.query(AvailabilitySlot)
        .filter(
            AvailabilitySlot.id == slot_id,
            AvailabilitySlot.lawyer_id == lawyer.id,
        )
        .with_for_update()
        .first()
    )
    if slot is None:
        raise HTTPException(status_code=404, detail="Availability slot not found.")
    if slot_is_booked(db, slot.id):
        raise HTTPException(status_code=409, detail="A booked slot cannot be removed.")
    slot.is_active = False
    db.commit()
    return {"id": slot.id, "is_active": False}


@router.post("/appointments", status_code=status.HTTP_201_CREATED)
def book_appointment(
    data: AppointmentCreate,
    principal: Principal = Depends(require_public_user),
    db: Session = Depends(get_db),
):
    request = (
        db.query(ConsultationRequest)
        .filter(
            ConsultationRequest.id == data.request_id,
            ConsultationRequest.user_id == principal.user.id,
        )
        .with_for_update()
        .first()
    )
    if request is None:
        raise HTTPException(status_code=404, detail="Consultation request not found.")
    if request.status != "approved":
        raise HTTPException(status_code=409, detail="Only approved requests can be booked.")
    existing_appointment = (
        db.query(Appointment)
        .filter(Appointment.request_id == request.id)
        .with_for_update()
        .first()
    )
    if existing_appointment and existing_appointment.status not in ("rejected", "cancelled"):
        raise HTTPException(status_code=409, detail="This request already has an active appointment.")

    slot = (
        db.query(AvailabilitySlot)
        .filter(AvailabilitySlot.id == data.slot_id)
        .with_for_update()
        .first()
    )
    if (
        slot is None
        or slot.lawyer_id != request.lawyer_id
        or not slot.is_active
        or slot.starts_at <= utc_now()
        or slot.mode != data.mode
    ):
        raise HTTPException(status_code=409, detail="Selected appointment slot is unavailable.")
    if slot_is_booked(db, slot.id, lock=True):
        raise HTTPException(status_code=409, detail="Selected appointment slot is already booked.")

    if existing_appointment:
        appointment = existing_appointment
        appointment.slot_id = slot.id
        appointment.proposed_slot_id = None
        appointment.mode = slot.mode
        appointment.status = "pending_confirmation"
        appointment.updated_at = utc_now()
    else:
        appointment = Appointment(
            request_id=request.id,
            slot_id=slot.id,
            mode=slot.mode,
            status="pending_confirmation",
        )
    db.add(appointment)
    db.flush()
    lawyer = db.get(LawyerProfile, request.lawyer_id)
    add_notification(
        db,
        lawyer.user_id,
        "appointment_booking",
        appointment.id,
        "A requested appointment is awaiting confirmation.",
    )
    db.commit()
    db.refresh(appointment)
    return appointment_payload(db, appointment)


@router.get("/appointments/my")
def list_my_appointments(
    principal: Principal = Depends(require_public_user),
    db: Session = Depends(get_db),
):
    appointments = (
        db.query(Appointment)
        .join(ConsultationRequest, Appointment.request_id == ConsultationRequest.id)
        .filter(ConsultationRequest.user_id == principal.user.id)
        .order_by(Appointment.created_at.desc())
        .all()
    )
    return {"appointments": [appointment_payload(db, item) for item in appointments]}


@router.patch("/appointments/{appointment_id}/cancel")
def cancel_my_appointment(
    appointment_id: int,
    principal: Principal = Depends(require_public_user),
    db: Session = Depends(get_db),
):
    appointment = (
        db.query(Appointment)
        .filter(Appointment.id == appointment_id)
        .with_for_update()
        .first()
    )
    request = db.get(ConsultationRequest, appointment.request_id) if appointment else None
    if request is None or request.user_id != principal.user.id:
        raise HTTPException(status_code=404, detail="Appointment not found.")
    if appointment.status not in ("pending_confirmation", "confirmed", "reschedule_proposed"):
        raise HTTPException(status_code=409, detail="Appointment can no longer be cancelled.")
    appointment.status = "cancelled"
    appointment.proposed_slot_id = None
    appointment.updated_at = utc_now()
    lawyer = db.get(LawyerProfile, request.lawyer_id)
    add_notification(
        db,
        lawyer.user_id,
        "appointment_update",
        appointment.id,
        "The user cancelled the appointment.",
    )
    db.commit()
    db.refresh(appointment)
    return appointment_payload(db, appointment)


@router.get("/lawyer/appointments")
def list_lawyer_appointments(
    principal: Principal = Depends(require_lawyer),
    db: Session = Depends(get_db),
):
    lawyer = require_lawyer_profile(db, principal.user.id)
    appointments = (
        db.query(Appointment)
        .join(ConsultationRequest, Appointment.request_id == ConsultationRequest.id)
        .filter(ConsultationRequest.lawyer_id == lawyer.id)
        .order_by(Appointment.created_at.desc())
        .all()
    )
    return {"appointments": [appointment_payload(db, item) for item in appointments]}


@router.patch("/lawyer/appointments/{appointment_id}/decision")
def decide_appointment(
    appointment_id: int,
    data: AppointmentDecision,
    principal: Principal = Depends(require_lawyer),
    db: Session = Depends(get_db),
):
    lawyer = require_lawyer_profile(db, principal.user.id)
    appointment = (
        db.query(Appointment)
        .filter(Appointment.id == appointment_id)
        .with_for_update()
        .first()
    )
    request = db.get(ConsultationRequest, appointment.request_id) if appointment else None
    if appointment is None or request is None or request.lawyer_id != lawyer.id:
        raise HTTPException(status_code=404, detail="Appointment not found.")
    cancellable_statuses = {"pending_confirmation", "confirmed", "reschedule_proposed"}
    if data.action == "cancel":
        if appointment.status not in cancellable_statuses:
            raise HTTPException(status_code=409, detail="Appointment can no longer be cancelled.")
    elif appointment.status != "pending_confirmation":
        raise HTTPException(status_code=409, detail="Appointment is no longer awaiting confirmation.")

    if data.action == "confirm":
        appointment.status = "confirmed"
    elif data.action == "reject":
        appointment.status = "rejected"
    elif data.action == "cancel":
        appointment.status = "cancelled"
    else:
        if data.proposed_slot_id is None:
            raise HTTPException(status_code=422, detail="A proposed slot is required.")
        proposed_slot = (
            db.query(AvailabilitySlot)
            .filter(AvailabilitySlot.id == data.proposed_slot_id)
            .with_for_update()
            .first()
        )
        if (
            proposed_slot is None
            or proposed_slot.lawyer_id != lawyer.id
            or not proposed_slot.is_active
            or proposed_slot.starts_at <= utc_now()
            or slot_is_booked(db, proposed_slot.id, lock=True)
        ):
            raise HTTPException(status_code=409, detail="Proposed slot is unavailable.")
        appointment.proposed_slot_id = proposed_slot.id
        appointment.status = "reschedule_proposed"

    appointment.updated_at = utc_now()
    add_notification(
        db,
        request.user_id,
        "appointment_update",
        appointment.id,
        f"Your appointment status is {appointment.status.replace('_', ' ')}.",
    )
    db.commit()
    db.refresh(appointment)
    return appointment_payload(db, appointment)


@router.post("/appointments/{appointment_id}/accept-reschedule")
def accept_reschedule(
    appointment_id: int,
    principal: Principal = Depends(require_public_user),
    db: Session = Depends(get_db),
):
    appointment = (
        db.query(Appointment)
        .filter(Appointment.id == appointment_id)
        .with_for_update()
        .first()
    )
    request = db.get(ConsultationRequest, appointment.request_id) if appointment else None
    if request is None or request.user_id != principal.user.id:
        raise HTTPException(status_code=404, detail="Appointment not found.")
    if appointment.status != "reschedule_proposed" or appointment.proposed_slot_id is None:
        raise HTTPException(status_code=409, detail="There is no proposed time to accept.")

    slot = (
        db.query(AvailabilitySlot)
        .filter(AvailabilitySlot.id == appointment.proposed_slot_id)
        .with_for_update()
        .first()
    )
    if (
        slot is None
        or slot.lawyer_id != request.lawyer_id
        or not slot.is_active
        or slot.starts_at <= utc_now()
    ):
        raise HTTPException(status_code=409, detail="Proposed slot is no longer available.")
    conflict = (
        db.query(Appointment.id)
        .filter(
            Appointment.id != appointment.id,
            Appointment.status.in_(("pending_confirmation", "confirmed", "reschedule_proposed")),
            (Appointment.slot_id == slot.id) | (Appointment.proposed_slot_id == slot.id),
        )
        .with_for_update()
        .first()
    )
    if conflict:
        raise HTTPException(status_code=409, detail="Proposed slot is already booked.")

    appointment.slot_id = slot.id
    appointment.mode = slot.mode
    appointment.proposed_slot_id = None
    appointment.status = "confirmed"
    appointment.updated_at = utc_now()
    lawyer = db.get(LawyerProfile, request.lawyer_id)
    add_notification(db, lawyer.user_id, "appointment_update", appointment.id, "The user accepted the proposed appointment time.")
    db.commit()
    db.refresh(appointment)
    return appointment_payload(db, appointment)


@router.get("/consultations/{request_id}/messages")
def list_consultation_messages(
    request_id: int,
    principal: Principal = Depends(require_public_user),
    db: Session = Depends(get_db),
):
    request = db.get(ConsultationRequest, request_id)
    if request is None or request.user_id != principal.user.id:
        raise HTTPException(status_code=404, detail="Consultation not found.")
    if request.status != "approved":
        raise HTTPException(status_code=403, detail="Chat is available only for approved requests.")
    messages = (
        db.query(ConsultationMessage)
        .filter(ConsultationMessage.request_id == request.id)
        .order_by(ConsultationMessage.created_at, ConsultationMessage.id)
        .all()
    )
    return {"messages": [_message_payload(db, item) for item in messages]}


@router.get("/lawyer/requests/{request_id}/messages")
def list_lawyer_messages(
    request_id: int,
    principal: Principal = Depends(require_lawyer),
    db: Session = Depends(get_db),
):
    lawyer = require_lawyer_profile(db, principal.user.id)
    request = db.get(ConsultationRequest, request_id)
    if request is None or request.lawyer_id != lawyer.id:
        raise HTTPException(status_code=404, detail="Consultation not found.")
    if request.status != "approved":
        raise HTTPException(status_code=403, detail="Chat is available only for approved requests.")
    messages = (
        db.query(ConsultationMessage)
        .filter(ConsultationMessage.request_id == request.id)
        .order_by(ConsultationMessage.created_at, ConsultationMessage.id)
        .all()
    )
    return {"messages": [_message_payload(db, item) for item in messages]}


@router.post("/consultations/{request_id}/messages", status_code=status.HTTP_201_CREATED)
def send_consultation_message(
    request_id: int,
    data: MessageCreate,
    principal: Principal = Depends(require_public_user),
    db: Session = Depends(get_db),
):
    request = db.get(ConsultationRequest, request_id)
    if request is None or request.user_id != principal.user.id:
        raise HTTPException(status_code=404, detail="Consultation not found.")
    return _save_message(db, request, principal.user.id, data.body)


@router.post("/lawyer/requests/{request_id}/messages", status_code=status.HTTP_201_CREATED)
def send_lawyer_message(
    request_id: int,
    data: MessageCreate,
    principal: Principal = Depends(require_lawyer),
    db: Session = Depends(get_db),
):
    lawyer = require_lawyer_profile(db, principal.user.id)
    request = db.get(ConsultationRequest, request_id)
    if request is None or request.lawyer_id != lawyer.id:
        raise HTTPException(status_code=404, detail="Consultation not found.")
    return _save_message(db, request, principal.user.id, data.body)


def _save_message(
    db: Session,
    request: ConsultationRequest,
    sender_id: int,
    body: str,
) -> dict:
    if request.status != "approved":
        raise HTTPException(status_code=403, detail="Chat is available only for approved requests.")
    normalized_body = body.strip()
    if not normalized_body:
        raise HTTPException(status_code=422, detail="Message must not be empty.")
    message = ConsultationMessage(
        request_id=request.id,
        sender_id=sender_id,
        body=normalized_body,
    )
    db.add(message)
    lawyer = db.get(LawyerProfile, request.lawyer_id)
    recipient_id = lawyer.user_id if sender_id == request.user_id else request.user_id
    add_notification(db, recipient_id, "consultation_message", request.id, "You have a new consultation message.")
    db.commit()
    db.refresh(message)
    return _message_payload(db, message)


def _message_payload(db: Session, message: ConsultationMessage) -> dict:
    profile = db.get(UserProfile, message.sender_id)
    lawyer = (
        db.query(LawyerProfile).filter(LawyerProfile.user_id == message.sender_id).first()
    )
    account = db.get(AuthUser, message.sender_id)
    return {
        "id": message.id,
        "sender_id": message.sender_id,
        "sender_name": (
            lawyer.full_name
            if lawyer
            else profile.full_name if profile else account.email if account else "Participant"
        ),
        "body": message.body,
        "created_at": message.created_at.isoformat() + "Z",
    }


@router.get("/notifications")
def list_notifications(
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    notifications = (
        db.query(UserNotification)
        .filter(UserNotification.recipient_id == principal.user.id)
        .order_by(UserNotification.created_at.desc(), UserNotification.id.desc())
        .limit(100)
        .all()
    )
    return {
        "notifications": [
            {
                "id": item.id,
                "event_type": item.event_type,
                "resource_id": item.resource_id,
                "message": item.message,
                "created_at": item.created_at.isoformat() + "Z",
                "read_at": item.read_at.isoformat() + "Z" if item.read_at else None,
            }
            for item in notifications
        ]
    }


@admin_router.patch("/{lawyer_id}/verification")
def verify_lawyer_profile(
    lawyer_id: int,
    data: LawyerVerification,
    principal: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
):
    del principal
    lawyer = db.get(LawyerProfile, lawyer_id)
    if lawyer is None:
        raise HTTPException(status_code=404, detail="Lawyer profile not found.")
    lawyer.is_verified = data.verified
    db.commit()
    return {"id": lawyer.id, "is_verified": lawyer.is_verified}