from app.admin.dataset_routes import router as dataset_router
from app.models.dataset_upload import DatasetUpload
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.court.case_routes import router as case_router

from app.admin.routes import router as admin_router
from app.admin.analytics import router as analytics_router
from app.court.routes import router as court_router
from app.models.court_case import CourtCase

app = FastAPI(
    title="Integrated Legal Assistance API",
    description="Shared backend for User, Lawyer, Court, and Admin modules",
    version="0.1.0",
)

# Allow the local React/Vite frontend to access the backend.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(court_router)
app.include_router(admin_router)
app.include_router(analytics_router)
app.include_router(case_router)
app.include_router(dataset_router)

@app.get("/")
def root():
    return {
        "message": "Integrated Legal Assistance API is running"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}
