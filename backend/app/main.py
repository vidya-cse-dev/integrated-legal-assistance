
from fastapi import FastAPI
from app.admin.routes import router as admin_router
from app.admin.analytics import router as analytics_router

from app.court.routes import router as court_router

app = FastAPI(
    title="Integrated Legal Assistance API",
    description="Shared backend for User, Lawyer, Court, and Admin modules",
    version="0.1.0",
)

app.include_router(court_router)
app.include_router(admin_router)
app.include_router(analytics_router)


@app.get("/")
def root():
    return {
        "message": "Integrated Legal Assistance API is running"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}
