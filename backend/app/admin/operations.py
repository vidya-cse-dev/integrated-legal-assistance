import json

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.security import Principal, require_admin
from app.db.database import get_db
from app.models.admin_services import AuditLog, SupportTicket
from app.models.auth_user import AuthUser
from app.models.court_access_request import CourtAccessRequest
from app.models.dataset_upload import DatasetUpload

router = APIRouter(prefix="/admin", tags=["Administration"])


def _count(db: Session, model, *conditions) -> int:
    query = db.query(func.count(model.id))
    if conditions:
        query = query.filter(*conditions)
    return int(query.scalar() or 0)


def _audit_entry(db: Session, entry: AuditLog) -> dict:
    actor = db.get(AuthUser, entry.actor_id) if entry.actor_id is not None else None
    try:
        details = json.loads(entry.details) if entry.details else None
    except json.JSONDecodeError:
        details = None
    return {
        "id": entry.id,
        "actor_email": actor.email if actor else None,
        "action": entry.action,
        "record_type": entry.record_type,
        "record_id": entry.record_id,
        "details": details,
        "created_at": entry.created_at,
    }


@router.get("/overview")
def get_admin_overview(
    db: Session = Depends(get_db),
    _admin: Principal = Depends(require_admin),
):
    requests = {
        state: _count(db, CourtAccessRequest, CourtAccessRequest.status == state)
        for state in ("pending", "approved", "rejected")
    }
    tickets = {
        state: _count(db, SupportTicket, SupportTicket.status == state)
        for state in ("open", "in_progress", "resolved", "closed")
    }
    activity = (
        db.query(AuditLog)
        .order_by(AuditLog.created_at.desc())
        .limit(10)
        .all()
    )
    return {
        "court_registrations": {
            "total": sum(requests.values()),
            **requests,
        },
        "datasets": {
            "total": _count(db, DatasetUpload),
            "pending": _count(
                db, DatasetUpload, DatasetUpload.approval_status == "pending"
            ),
            "valid": _count(
                db, DatasetUpload, DatasetUpload.validation_status == "valid"
            ),
            "invalid": _count(
                db, DatasetUpload, DatasetUpload.validation_status == "invalid"
            ),
        },
        "helpdesk": {
            "open": tickets["open"],
            "in_progress": tickets["in_progress"],
            "resolved": tickets["resolved"],
            "closed": tickets["closed"],
        },
        "recent_activity": [_audit_entry(db, entry) for entry in activity],
    }


@router.get("/notifications")
def get_admin_notifications(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    _admin: Principal = Depends(require_admin),
):
    notifications = []
    for item in (
        db.query(CourtAccessRequest)
        .filter(CourtAccessRequest.status == "pending")
        .order_by(CourtAccessRequest.created_at.desc())
        .limit(limit)
        .all()
    ):
        notifications.append({
            "id": f"registration-{item.id}",
            "type": "court_registration",
            "title": "Court staff registration requires review",
            "detail": f"{item.court_name} · {item.contact_person}",
            "created_at": item.created_at,
        })

    for item in (
        db.query(DatasetUpload)
        .filter(DatasetUpload.approval_status == "pending")
        .order_by(DatasetUpload.created_at.desc())
        .limit(limit)
        .all()
    ):
        notifications.append({
            "id": f"dataset-{item.id}",
            "type": "dataset_upload",
            "title": "Dataset requires review",
            "detail": item.filename,
            "created_at": item.created_at,
        })

    for item in (
        db.query(SupportTicket)
        .filter(SupportTicket.status.in_(("open", "in_progress")))
        .order_by(SupportTicket.updated_at.desc())
        .limit(limit)
        .all()
    ):
        notifications.append({
            "id": f"ticket-{item.id}",
            "type": "support_ticket",
            "title": f"Support ticket {item.ticket_key} needs attention",
            "detail": item.subject,
            "created_at": item.updated_at,
        })
    notifications.sort(key=lambda item: item["created_at"], reverse=True)
    return notifications[:limit]


@router.get("/audit-logs")
def list_audit_logs(
    record_type: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    _admin: Principal = Depends(require_admin),
):
    query = db.query(AuditLog)
    if record_type:
        query = query.filter(AuditLog.record_type == record_type)
    entries = query.order_by(AuditLog.created_at.desc()).limit(limit).all()
    return [_audit_entry(db, entry) for entry in entries]


@router.get("/users")
def list_admin_users(
    db: Session = Depends(get_db),
    _admin: Principal = Depends(require_admin),
):
    users = (
        db.query(AuthUser)
        .filter(AuthUser.role == "admin", AuthUser.is_active.is_(True))
        .order_by(AuthUser.email)
        .all()
    )
    return [{"id": user.id, "email": user.email} for user in users]
