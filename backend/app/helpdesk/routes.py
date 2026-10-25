import secrets
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.security import Principal, get_current_principal, require_admin, require_approved_staff
from app.db.database import get_db
from app.models.admin_services import (
    SupportTicket,
    TicketInternalNote,
    TicketStatusHistory,
)
from app.models.auth_user import AuthUser
from app.schemas.admin_services import TicketCreate, TicketNoteCreate, TicketUpdate
from app.services.audit import record_audit
from app.services.notifications import send_admin_email

router = APIRouter(prefix="/helpdesk/tickets", tags=["Helpdesk"])


def _ticket_dict(db: Session, ticket: SupportTicket) -> dict:
    requester = db.get(AuthUser, ticket.requester_id)
    assigned = (
        db.get(AuthUser, ticket.assigned_admin_id)
        if ticket.assigned_admin_id is not None
        else None
    )
    return {
        "id": ticket.id,
        "ticket_key": ticket.ticket_key,
        "subject": ticket.subject,
        "description": ticket.description,
        "category": ticket.category,
        "priority": ticket.priority,
        "status": ticket.status,
        "requester_email": requester.email if requester else "",
        "assigned_admin_email": assigned.email if assigned else None,
        "resolution_notes": ticket.resolution_notes,
        "created_at": ticket.created_at,
        "updated_at": ticket.updated_at,
    }


def _get_ticket(db: Session, ticket_id: int, principal: Principal) -> SupportTicket:
    query = db.query(SupportTicket).filter(SupportTicket.id == ticket_id)
    if principal.user.role != "admin":
        query = query.filter(SupportTicket.requester_id == principal.user.id)
    ticket = query.first()
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    return ticket


@router.post("", status_code=status.HTTP_201_CREATED)
def create_ticket(
    ticket_data: TicketCreate,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_approved_staff),
):
    ticket = SupportTicket(
        ticket_key=f"NM-SUP-{secrets.token_hex(5).upper()}",
        subject=ticket_data.subject.strip(),
        description=ticket_data.description.strip(),
        category=ticket_data.category,
        priority=ticket_data.priority,
        status="open",
        requester_id=principal.user.id,
    )
    db.add(ticket)
    db.flush()
    db.add(
        TicketStatusHistory(
            ticket_id=ticket.id,
            changed_by_id=principal.user.id,
            previous_status=None,
            new_status="open",
        )
    )
    record_audit(
        db,
        actor_id=principal.user.id,
        action="ticket_created",
        record_type="support_ticket",
        record_id=ticket.id,
        details={"priority": ticket.priority, "category": ticket.category},
    )
    db.commit()
    db.refresh(ticket)
    send_admin_email(
        subject=f"New helpdesk ticket: {ticket.ticket_key}",
        body=(
            f"A court staff member submitted a support ticket.\n"
            f"Ticket: {ticket.ticket_key}\n"
            f"Subject: {ticket.subject}\n"
            f"Priority: {ticket.priority}\n"
        ),
    )
    return _ticket_dict(db, ticket)


@router.get("")
def list_tickets(
    status_filter: str | None = Query(default=None, alias="status"),
    category: str | None = None,
    priority: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    query = db.query(SupportTicket)
    if principal.user.role != "admin":
        query = query.filter(SupportTicket.requester_id == principal.user.id)
    if status_filter:
        query = query.filter(SupportTicket.status == status_filter.lower().replace(" ", "_"))
    if category:
        query = query.filter(SupportTicket.category == category)
    if priority:
        query = query.filter(SupportTicket.priority == priority)
    return [
        _ticket_dict(db, ticket)
        for ticket in query.order_by(SupportTicket.updated_at.desc()).limit(limit).all()
    ]


@router.get("/{ticket_id}")
def get_ticket(
    ticket_id: int,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    ticket = _get_ticket(db, ticket_id, principal)
    history = (
        db.query(TicketStatusHistory)
        .filter(TicketStatusHistory.ticket_id == ticket.id)
        .order_by(TicketStatusHistory.created_at.asc())
        .all()
    )
    result = _ticket_dict(db, ticket)
    result["status_history"] = [
        {
            "previous_status": event.previous_status,
            "new_status": event.new_status,
            "note": event.note,
            "changed_by_email": (
                db.get(AuthUser, event.changed_by_id).email
                if db.get(AuthUser, event.changed_by_id)
                else ""
            ),
            "created_at": event.created_at,
        }
        for event in history
    ]
    if principal.user.role == "admin":
        notes = (
            db.query(TicketInternalNote)
            .filter(TicketInternalNote.ticket_id == ticket.id)
            .order_by(TicketInternalNote.created_at.asc())
            .all()
        )
        result["internal_notes"] = [
            {
                "body": note.body,
                "author_email": (
                    db.get(AuthUser, note.author_id).email
                    if db.get(AuthUser, note.author_id)
                    else ""
                ),
                "created_at": note.created_at,
            }
            for note in notes
        ]
    return result


@router.patch("/{ticket_id}")
def update_ticket(
    ticket_id: int,
    update: TicketUpdate,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_admin),
):
    ticket = (
        db.query(SupportTicket)
        .filter(SupportTicket.id == ticket_id)
        .with_for_update()
        .first()
    )
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    changes = update.model_dump(exclude_unset=True)
    if "assigned_admin_id" in changes and changes["assigned_admin_id"] is not None:
        assignee = db.get(AuthUser, changes["assigned_admin_id"])
        if assignee is None or assignee.role != "admin" or not assignee.is_active:
            raise HTTPException(
                status_code=400,
                detail="The assignee must be an active administrator.",
            )
    previous_status = ticket.status
    if "status" in changes and changes["status"] != previous_status:
        ticket.status = changes["status"]
        db.add(
            TicketStatusHistory(
                ticket_id=ticket.id,
                changed_by_id=principal.user.id,
                previous_status=previous_status,
                new_status=ticket.status,
            )
        )
    if "assigned_admin_id" in changes:
        ticket.assigned_admin_id = changes["assigned_admin_id"]
    if "resolution_notes" in changes:
        ticket.resolution_notes = (changes["resolution_notes"] or "").strip() or None
    if ticket.status == "resolved" and not ticket.resolution_notes:
        raise HTTPException(
            status_code=400,
            detail="Resolution notes are required when resolving a ticket.",
        )
    ticket.updated_at = datetime.utcnow()
    record_audit(
        db,
        actor_id=principal.user.id,
        action="ticket_updated",
        record_type="support_ticket",
        record_id=ticket.id,
        details={
            "status": ticket.status,
            "assigned_admin_id": ticket.assigned_admin_id,
        },
    )
    db.commit()
    db.refresh(ticket)
    return _ticket_dict(db, ticket)


@router.post("/{ticket_id}/internal-notes", status_code=status.HTTP_201_CREATED)
def add_internal_note(
    ticket_id: int,
    note_data: TicketNoteCreate,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_admin),
):
    ticket = db.get(SupportTicket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    note = TicketInternalNote(
        ticket_id=ticket.id,
        author_id=principal.user.id,
        body=note_data.body.strip(),
    )
    db.add(note)
    record_audit(
        db,
        actor_id=principal.user.id,
        action="ticket_internal_note_added",
        record_type="support_ticket",
        record_id=ticket.id,
    )
    db.commit()
    db.refresh(note)
    return {
        "body": note.body,
        "author_email": principal.user.email,
        "created_at": note.created_at,
    }
