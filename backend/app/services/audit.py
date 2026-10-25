import json
from typing import Any

from sqlalchemy.orm import Session

from app.models.admin_services import AuditLog


def record_audit(
    db: Session,
    *,
    actor_id: int | None,
    action: str,
    record_type: str,
    record_id: int | str,
    details: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditLog(
            actor_id=actor_id,
            action=action,
            record_type=record_type,
            record_id=str(record_id),
            details=json.dumps(details, separators=(",", ":")) if details else None,
        )
    )
