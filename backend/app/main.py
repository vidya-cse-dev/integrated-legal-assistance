
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.user.auth_routes import router as auth_router
from app.admin.routes import router as admin_router
from app.admin.analytics import router as analytics_router
from app.court.routes import router as court_router
from app.user.routes import router as user_router
from app.user.legal_query_routes import router as legal_query_router
from app.user.legal_query_classification_routes import router as legal_query_classification_router
from app.user.legalchat_route import router as legalchat_router
from app.user.consultation_routes import router as consultation_router
from app.user.lawyer_recommendation_routes import router as lawyer_recommendation_router
app = FastAPI(
    title="Integrated Legal Assistance API",
    description="Shared backend for User, Lawyer, Court, and Admin modules",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(court_router)
app.include_router(admin_router)
app.include_router(analytics_router)
app.include_router(user_router)
app.include_router(auth_router)
app.include_router(legal_query_router)
app.include_router(legal_query_classification_router)
app.include_router(legalchat_router)
app.include_router(consultation_router)
app.include_router(lawyer_recommendation_router)


@app.get("/")
def root():
    return {"message": "Integrated Legal Assistance API is running"}


@app.get("/health")
def health_check():
    return {"status": "healthy"}
