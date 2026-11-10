from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.security import Principal, require_admin
from app.db.database import get_db

router = APIRouter(prefix="/admin/lawyer-profiles", tags=["Lawyer Profiles"])


class LawyerLinkUpdate(BaseModel):
    auth_user_id: int | None


@router.get("")
def list_lawyer_profiles(
    _admin: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
):
    lawyers = db.execute(text("""
        SELECT l.id, l.source_lawyer_id, l.name, l.specialization,
               l.is_demo, l.auth_user_id, u.email AS auth_email,
               u.is_active AS auth_is_active, u.created_at AS auth_created_at
        FROM lawyers AS l
        LEFT JOIN auth_users AS u ON u.id = l.auth_user_id
        WHERE l.is_active = 1
        ORDER BY l.name, l.id
    """)).mappings().all()
    accounts = db.execute(text("""
        SELECT u.id, u.full_name, u.email,
               (SELECT l.id FROM lawyers AS l WHERE l.auth_user_id = u.id) AS linked_lawyer_id
        FROM auth_users AS u
        WHERE u.role = 'lawyer' AND u.is_active = 1
        ORDER BY u.email
    """)).mappings().all()
    return {
        "lawyers": [dict(lawyer) for lawyer in lawyers],
        "lawyer_accounts": [dict(account) for account in accounts],
    }


@router.put("/{lawyer_id}")
def link_lawyer_profile(
    lawyer_id: int,
    data: LawyerLinkUpdate,
    _admin: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
):
    lawyer = db.execute(
        text("SELECT id FROM lawyers WHERE id = :lawyer_id AND is_active = 1 AND is_demo = 0"),
        {"lawyer_id": lawyer_id},
    ).first()
    if lawyer is None:
        raise HTTPException(status_code=404, detail="Active directory lawyer was not found.")

    if data.auth_user_id is not None:
        account = db.execute(
            text("""
                SELECT id FROM auth_users
                WHERE id = :user_id AND role = 'lawyer' AND is_active = 1
            """),
            {"user_id": data.auth_user_id},
        ).first()
        if account is None:
            raise HTTPException(status_code=404, detail="Active lawyer account was not found.")
        other_link = db.execute(
            text("SELECT id FROM lawyers WHERE auth_user_id = :user_id AND id <> :lawyer_id"),
            {"user_id": data.auth_user_id, "lawyer_id": lawyer_id},
        ).first()
        if other_link is not None:
            raise HTTPException(status_code=409, detail="This account is already linked to another profile.")

    db.execute(
        text("UPDATE lawyers SET auth_user_id = :user_id WHERE id = :lawyer_id"),
        {"user_id": data.auth_user_id, "lawyer_id": lawyer_id},
    )
    db.commit()
    return {"message": "Lawyer profile link updated."}