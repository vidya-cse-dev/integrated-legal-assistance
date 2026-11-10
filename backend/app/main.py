
import os

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.admin.dataset_routes import router as dataset_router
from app.admin.document_routes import router as admin_document_router
from app.admin.operations import router as operations_router
from app.admin.routes import router as admin_router
from app.admin.analytics import router as analytics_router
from app.admin.lawyer_profiles import router as admin_lawyer_profiles_router

from app.auth.routes import router as auth_router
from app.core.security import Principal, require_admin

from app.court.document_routes import router as document_router
from app.court.case_routes import router as case_router
from app.court.routes import router as court_router

from app.db.database import get_db
from app.helpdesk.routes import router as helpdesk_router

from app.models.admin_services import (
    AuditLog,
    CourtDocument,
    SupportTicket,
    TicketInternalNote,
    TicketStatusHistory,
)
from app.models.auth_user import AuthUser, StaffInvite
from app.models.dataset_upload import DatasetUpload
from app.models.court_case import CourtCase
from app.models.uploaded_case_status import UploadedCaseStatus

from app.user.auth_routes import router as user_auth_router
from app.user.routes import router as user_router
from app.user.legal_query_routes import router as legal_query_router
from app.user.legal_query_classification_routes import router as legal_query_classification_router
from app.user.legalchat_route import router as legalchat_router
from app.user.consultation_routes import router as consultation_router

# Lawyer Layer
from app.lawyer.routes import router as lawyer_router
from app.lawyer.profile_routes import (
    public_photo_router as public_lawyer_photo_router,
    router as lawyer_profile_router,
)
from app.lawyer.analytics_routes import router as lawyer_analytics_router

from app.user.lawyer_recommendation_routes import router as lawyer_recommendation_router
app = FastAPI(
    title="Integrated Legal Assistance API",
    description="Shared backend for User, Lawyer, Court, and Admin modules",
    version="0.1.0",
)


default_frontend_origins = {
    f"http://{host}:{port}"
    for host in ("localhost", "127.0.0.1")
    for port in (5173, 5174, 5175)
}

configured_frontend_origins = os.getenv("CORS_ORIGINS")

frontend_origins = (
    [
        origin.strip()
        for origin in configured_frontend_origins.split(",")
        if origin.strip()
    ]
    if configured_frontend_origins
    else sorted(default_frontend_origins)
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=frontend_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Existing Court routes
app.include_router(court_router)
app.include_router(case_router)
app.include_router(document_router)

# Existing Admin routes
app.include_router(admin_router)
app.include_router(analytics_router)
app.include_router(admin_lawyer_profiles_router)
app.include_router(dataset_router)
app.include_router(operations_router)
app.include_router(admin_document_router)
app.include_router(auth_router)
app.include_router(helpdesk_router)

# Existing User routes
app.include_router(user_router)
app.include_router(user_auth_router)
app.include_router(legal_query_router)
app.include_router(legal_query_classification_router)
app.include_router(legalchat_router)
app.include_router(consultation_router)
app.include_router(lawyer_recommendation_router)

# Lawyer Layer
app.include_router(lawyer_router)
app.include_router(lawyer_profile_router)
app.include_router(lawyer_analytics_router)
app.include_router(public_lawyer_photo_router)


@app.get("/")
def root():
    return {
        "message": "Integrated Legal Assistance API is running"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}


@app.get("/admin/system/health")
def system_health(
    db: Session = Depends(get_db),
    _admin: Principal = Depends(require_admin),
):
    try:
        db.execute(text("SELECT 1"))
        database_status = "healthy"
    except SQLAlchemyError:
        db.rollback()
        database_status = "unavailable"

    email_configured = all(
        os.getenv(key)
        for key in (
            "ADMIN_EMAIL",
            "SMTP_HOST",
            "SMTP_USERNAME",
            "SMTP_PASSWORD",
        )
    )

    overall = "healthy" if database_status == "healthy" else "degraded"

    return {
        "api": "healthy",
        "database": database_status,
        "email_notifications_configured": email_configured,
        "status": overall,
    }
