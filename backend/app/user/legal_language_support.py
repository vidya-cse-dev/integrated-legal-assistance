import os
from typing import Literal

import httpx
from fastapi import HTTPException

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma3:4b").strip()
SUPPORTED_LANGUAGES = (
    "English",
    "Kannada",
    "Hindi",
    "Tamil",
    "Telugu",
    "Malayalam",
    "Marathi",
    "Bengali",
)
LANGUAGE_SCRIPT_RANGES = {
    "Kannada": ((0x0C80, 0x0CFF),),
    "Hindi": ((0x0900, 0x097F),),
    "Marathi": ((0x0900, 0x097F),),
    "Tamil": ((0x0B80, 0x0BFF),),
    "Telugu": ((0x0C00, 0x0C7F),),
    "Malayalam": ((0x0D00, 0x0D7F),),
    "Bengali": ((0x0980, 0x09FF),),
}
SupportedLanguage = Literal[
    "English",
    "Kannada",
    "Hindi",
    "Tamil",
    "Telugu",
    "Malayalam",
    "Marathi",
    "Bengali",
]


def contains_language_script(text: str, language: str) -> bool:
    ranges = LANGUAGE_SCRIPT_RANGES.get(language, ())
    alphabetic_characters = [character for character in text if character.isalpha()]
    if not alphabetic_characters:
        return False
    script_characters = sum(
        any(start <= ord(character) <= end for start, end in ranges)
        for character in alphabetic_characters
    )
    return script_characters / len(alphabetic_characters) >= 0.3


async def translate_legal_question_to_english(
    question: str,
    language: str,
) -> str:
    if language not in SUPPORTED_LANGUAGES:
        raise HTTPException(
            status_code=422,
            detail="Please select a supported language.",
        )
    if language == "English":
        return question
    if not OLLAMA_MODEL:
        raise HTTPException(
            status_code=503,
            detail="The Ollama model is not configured. Set OLLAMA_MODEL.",
        )

    payload = {
        "model": OLLAMA_MODEL,
        "stream": False,
        "messages": [
            {
                "role": "system",
                "content": (
                    f"Translate the user's legal question from {language} into "
                    "English for document search. If it is already in English, "
                    "return it unchanged. Preserve names and legal terms. "
                    "Translate only; do not answer, classify, or add facts. "
                    "Return only the translated question."
                ),
            },
            {"role": "user", "content": question},
        ],
    }

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(OLLAMA_URL, json=payload)
            response.raise_for_status()
            result = response.json()
    except httpx.TimeoutException as exc:
        raise HTTPException(
            status_code=504,
            detail="Question translation timed out. Please try again.",
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail="Ollama returned an error while translating the question.",
        ) from exc
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=503,
            detail="Cannot connect to Ollama to translate the question.",
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=502,
            detail="Ollama returned an unreadable translation response.",
        ) from exc

    message = result.get("message") if isinstance(result, dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    translated_question = content.strip() if isinstance(content, str) else ""
    if not translated_question or len(translated_question) > 5000:
        raise HTTPException(
            status_code=502,
            detail="Ollama did not return a usable English question translation.",
        )
    if contains_language_script(translated_question, language):
        raise HTTPException(
            status_code=502,
            detail=(
                f"The question could not be reliably translated from {language}. "
                "Please rephrase it or try again."
            ),
        )
    return translated_question
