
from fastapi import FastAPI

app = FastAPI(
    title="Integrated Legal Assistance API",
    description="Shared backend for User, Lawyer, Court, and Admin modules",
    version="0.1.0",
)


@app.get("/")
def root():
    return {
        "message": "Integrated Legal Assistance API is running"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}
