
import os

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import Principal, require_public_user
from app.db.database import get_db
from app.models.legal_workflow import LegalQuery

router = APIRouter(
    prefix="/api/v1",
    tags=["Legal Chat"],
)

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_MODEL = "gemma3:4b"


def _baseline_guidance(language: str) -> str:
    normalized_language = language.strip().casefold()
    if normalized_language in {"hindi", "हिन्दी", "हिंदी"}:
        return (
            "स्वचालित कानूनी जानकारी सेवा अभी उपलब्ध नहीं है। सामान्य अगले कदम के रूप में "
            "संबंधित दस्तावेज़ और संदेश सुरक्षित रखें, घटनाओं की तारीख़वार सूची बनाएँ, "
            "अपने क्षेत्राधिकार की पुष्टि करें और मामले-विशेष निर्णय से पहले योग्य वकील से सलाह लें। "
            "इस उत्तर में कोई कानून या उद्धरण तैयार नहीं किया गया है।"
        )
    if normalized_language in {"kannada", "ಕನ್ನಡ"}:
        return (
            "ಸ್ವಯಂಚಾಲಿತ ಕಾನೂನು ಮಾಹಿತಿ ಸೇವೆ ಈಗ ಲಭ್ಯವಿಲ್ಲ. ಸಾಮಾನ್ಯ ಮುಂದಿನ ಹಂತವಾಗಿ ಸಂಬಂಧಿತ "
            "ದಾಖಲೆಗಳು ಮತ್ತು ಸಂದೇಶಗಳನ್ನು ಉಳಿಸಿ, ಘಟನೆಗಳ ಕಾಲಕ್ರಮವನ್ನು ಬರೆಯಿರಿ, ನಿಮ್ಮ "
            "ನ್ಯಾಯವ್ಯಾಪ್ತಿಯನ್ನು ಖಚಿತಪಡಿಸಿ ಮತ್ತು ಪ್ರಕರಣಕ್ಕೆ ಸಂಬಂಧಿಸಿದ ನಿರ್ಧಾರಕ್ಕೂ ಮೊದಲು "
            "ಅರ್ಹ ವಕೀಲರನ್ನು ಸಂಪರ್ಕಿಸಿ. ಈ ಉತ್ತರದಲ್ಲಿ ಯಾವುದೇ ಕಾನೂನು ಅಥವಾ ಉಲ್ಲೇಖವನ್ನು ರಚಿಸಲಾಗಿಲ್ಲ."
        )
    return (
        "Automated legal information is temporarily unavailable. General next steps: "
        "keep relevant documents and messages, write a dated timeline, confirm your "
        "jurisdiction, and consult a qualified lawyer before taking case-specific action. "
        "No law or citation was generated for this response."
    )


class LegalChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=5000)
    language: str = Field(default="English", min_length=2, max_length=30)
    category: str = Field(default="General", min_length=1, max_length=100)


@router.post("/legal-chat")
async def legal_chat(
    data: LegalChatRequest,
    principal: Principal = Depends(require_public_user),
    db: Session = Depends(get_db),
):
    question = data.question.strip()

    if not question:
        raise HTTPException(
            status_code=400,
            detail="Please enter a legal question.",
        )

    query = LegalQuery(
        user_id=principal.user.id,
        question=question,
        category=data.category.strip() or "General",
        analysis_status="pending",
    )
    db.add(query)
    db.commit()
    db.refresh(query)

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

        query.answer = answer
        query.analysis_status = "answered"
        db.commit()

        return {"answer": answer, "query_id": query.id}

    except HTTPException:
        query.answer = _baseline_guidance(data.language)
        query.analysis_status = "baseline"
        db.commit()
        return {
            "answer": query.answer,
            "query_id": query.id,
            "analysis_status": query.analysis_status,
            "source": "transparent_baseline",
        }
    except httpx.TimeoutException:
        query.answer = _baseline_guidance(data.language)
        query.analysis_status = "baseline"
        db.commit()
        return {
            "answer": query.answer,
            "query_id": query.id,
            "analysis_status": query.analysis_status,
            "source": "transparent_baseline",
        }
    except httpx.HTTPStatusError:
        query.answer = _baseline_guidance(data.language)
        query.analysis_status = "baseline"
        db.commit()
        return {
            "answer": query.answer,
            "query_id": query.id,
            "analysis_status": query.analysis_status,
            "source": "transparent_baseline",
        }
    except httpx.RequestError:
        query.answer = _baseline_guidance(data.language)
        query.analysis_status = "baseline"
        db.commit()
        return {
            "answer": query.answer,
            "query_id": query.id,
            "analysis_status": query.analysis_status,
            "source": "transparent_baseline",
        }
    except Exception as exc:
        query.answer = _baseline_guidance(data.language)
        query.analysis_status = "baseline"
        db.commit()
        return {
            "answer": query.answer,
            "query_id": query.id,
            "analysis_status": query.analysis_status,
            "source": "transparent_baseline",
        }
