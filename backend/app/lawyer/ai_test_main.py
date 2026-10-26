from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.lawyer.routes import router as lawyer_router

app = FastAPI(
    title="AI Case Analysis Test API",
    version="0.1.0",
)

# Allow requests from the React frontend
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

# Register the AI Case Analysis endpoint
app.include_router(lawyer_router)