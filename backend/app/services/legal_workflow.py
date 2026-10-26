from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.legal_workflow import (
    Appointment,
    AvailabilitySlot,
    ConsultationRequest,
    LawyerProfile,
    LegalQuery,
    UserNotification,
    UserProfile,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def require_lawyer_profile(db: Session, account_id: int) -> LawyerProfile:
    profile = (
        db.query(LawyerProfile)
        .filter(LawyerProfile.user_id == account_id)
        .with_for_update()
        .first()
    )
    if profile is None or not profile.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="An active lawyer profile is required.",
        )
    return profile


def add_notification(
    db: Session,
    recipient_id: int,
    event_type: str,
    resource_id: int,
    message: str,
) -> None:
    db.add(
        UserNotification(
            recipient_id=recipient_id,
            event_type=event_type,
            resource_id=resource_id,
            message=message,
        )
    )


def slot_is_booked(db: Session, slot_id: int, lock: bool = False) -> bool:
    query = db.query(Appointment.id).filter(
        Appointment.status.in_(
            (
                "pending_confirmation",
                "confirmed",
                "reschedule_proposed",
            )
        ),
        or_(
            Appointment.slot_id == slot_id,
            Appointment.proposed_slot_id == slot_id,
        ),
    )
    if lock:
        query = query.with_for_update()
    return query.first() is not None


def request_payload(
    db: Session,
    request: ConsultationRequest,
    include_requester: bool = False,
) -> dict:
    lawyer = db.get(LawyerProfile, request.lawyer_id)
    query = db.get(LegalQuery, request.legal_query_id) if request.legal_query_id else None
    result = {
        "id": request.id,
        "user_id": request.user_id,
        "lawyer_id": request.lawyer_id,
        "legal_query_id": request.legal_query_id,
        "subject": request.subject,
        "description": request.description,
        "legal_query": query.question if query else None,
        "status": request.status,
        "created_at": request.created_at.isoformat() + "Z",
        "updated_at": request.updated_at.isoformat() + "Z",
        "decided_at": (
            request.decided_at.isoformat() + "Z" if request.decided_at else None
        ),
        "lawyer": (
            {
                "id": lawyer.id,
                "name": lawyer.full_name,
                "specialization": lawyer.specialization,
                "city": lawyer.city,
            }
            if lawyer
            else None
        ),
    }
    if include_requester:
        profile = db.get(UserProfile, request.user_id)
        result["requester"] = {
            "id": request.user_id,
            "name": profile.full_name if profile else "User",
        }
    appointment = (
        db.query(Appointment)
        .filter(Appointment.request_id == request.id)
        .first()
    )
    result["appointment"] = appointment_payload(db, appointment) if appointment else None
    return result


def appointment_payload(db: Session, appointment: Appointment) -> dict:
    slot = db.get(AvailabilitySlot, appointment.slot_id)
    proposed_slot = (
        db.get(AvailabilitySlot, appointment.proposed_slot_id)
        if appointment.proposed_slot_id
        else None
    )
    request = db.get(ConsultationRequest, appointment.request_id)
    lawyer = db.get(LawyerProfile, request.lawyer_id) if request else None
    requester = db.get(UserProfile, request.user_id) if request else None
    query = db.get(LegalQuery, request.legal_query_id) if request and request.legal_query_id else None
    return {
        "id": appointment.id,
        "request_id": appointment.request_id,
        "status": appointment.status,
        "mode": appointment.mode,
        "starts_at": slot.starts_at.isoformat() + "Z" if slot else None,
        "ends_at": slot.ends_at.isoformat() + "Z" if slot else None,
        "proposed_starts_at": (
            proposed_slot.starts_at.isoformat() + "Z" if proposed_slot else None
        ),
        "proposed_ends_at": (
            proposed_slot.ends_at.isoformat() + "Z" if proposed_slot else None
        ),
        "proposed_mode": proposed_slot.mode if proposed_slot else None,
        "created_at": appointment.created_at.isoformat() + "Z",
        "updated_at": appointment.updated_at.isoformat() + "Z",
        "subject": request.subject if request else None,
        "description": request.description if request else None,
        "legal_query": query.question if query else None,
        "requester": requester.full_name if requester else None,
        "lawyer": lawyer.full_name if lawyer else None,
    }