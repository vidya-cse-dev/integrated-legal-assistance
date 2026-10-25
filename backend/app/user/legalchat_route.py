
import os

import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.user.auth_routes import bearer_scheme, get_jwt_secret, JWT_ALGORITHM

router = APIRouter(
    prefix="/api/v1",
    tags=["Legal Chat"],
)

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_MODEL = "gemma3:4b"


class LegalChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=5000)
    language: str = "English"
    category: str = "General"


@router.post("/legal-chat")
async def legal_chat(
    data: LegalChatRequest,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    question = data.question.strip()

    if not question:
        raise HTTPException(
            status_code=400,
            detail="Please enter a legal question.",
        )

    # Identify the logged-in user from the JWT token.
    try:
        payload = jwt.decode(
            credentials.credentials,
            get_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
        )
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token. Please log in again.",
        )

    # Confirm that the user exists and is active.
    user = db.execute(
        text("""
            SELECT id FROM users
            WHERE id = :user_id AND is_active = 1
        """),
        {"user_id": user_id},
    ).first()

    if not user:
        raise HTTPException(
            status_code=401,
            detail="User not found or inactive.",
        )

    payload = {
        "model": OLLAMA_MODEL,
        "stream": False,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are NyayaMarga, a friendly Indian legal "
                    "information assistant. Reply in "
                    f"{data.language}. Use simple everyday words. "
                    "Answer directly in 2-4 short sentences. "
                    "Explain practical next steps and relevant "
                    "documents when useful. Consider the legal "
                    f"category: {data.category}. Never invent laws "
                    "or legal citations. Ask one short question "
                    "if essential details are missing. "
                    "Give general information, not guaranteed "
                    "legal advice."
                ),
            },
            {
                "role": "user",
                "content": question,
            },
        ],
    }

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                OLLAMA_URL,
                json=payload,
            )
            response.raise_for_status()
            result = response.json()

        answer = result.get("message", {}).get("content", "").strip()

        if not answer:
            raise HTTPException(
                status_code=502,
                detail="Ollama returned an empty response.",
            )

        # Save the question only after the AI responds successfully.
        db.execute(
            text("""
                INSERT INTO legal_queries
                    (user_id, question, category, status, created_at)
                VALUES
                    (:user_id, :question, :category, :status, NOW())
            """),
            {
                "user_id": user_id,
                "question": question,
                "category": data.category,
                "status": "submitted",
            },
        )
        db.commit()

        return {"answer": answer}

    except HTTPException:
        db.rollback()
        raise
    except httpx.TimeoutException:
        db.rollback()
        raise HTTPException(
            status_code=504,
            detail="AI response timed out. Please try again.",
        )
    except httpx.HTTPStatusError:
        db.rollback()
        raise HTTPException(
            status_code=502,
            detail="Ollama returned an error. Check the model and Ollama service.",
        )
    except httpx.RequestError:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="Cannot connect to Ollama. Make sure Ollama is running.",
        )
    except Exception:
        db.rollback()
        raise
