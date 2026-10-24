
from fastapi import FastAPI
from app.lawyer.routes import router as lawyer_router

app = FastAPI(
    title="Integrated Legal Assistance API",
    description="Shared backend for User, Lawyer, Court, and Admin modules",
    version="0.1.0",
)
app.include_router(lawyer_router)


@app.get("/")
def root():
    return {
        "message": "Integrated Legal Assistance API is running"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}
