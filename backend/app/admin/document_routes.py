from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.security import Principal, require_admin
from app.db.database import get_db
from app.models.admin_services import CourtDocument
from app.models.auth_user import AuthUser
from app.models.court_case import CourtCase

router = APIRouter(prefix="/admin/documents", tags=["Court Documents"])


@router.get("")
def list_documents(
    case_id: int | None = None,
    db: Session = Depends(get_db),
    _admin: Principal = Depends(require_admin),
):
    query = (
        db.query(CourtDocument, CourtCase, AuthUser)
        .join(CourtCase, CourtDocument.case_id == CourtCase.id)
        .join(AuthUser, CourtDocument.uploaded_by_id == AuthUser.id)
    )
    if case_id is not None:
        query = query.filter(CourtDocument.case_id == case_id)
    rows = query.order_by(CourtDocument.uploaded_at.desc()).limit(500).all()
    return [
        {
            "id": document.id,
            "case_id": case.id,
            "case_number": case.case_number,
            "court_name": case.court_name,
            "filename": document.filename,
            "document_type": document.document_type,
            "size_bytes": document.size_bytes,
            "uploaded_by": uploader.email,
            "uploaded_at": document.uploaded_at,
        }
        for document, case, uploader in rows
    ]
