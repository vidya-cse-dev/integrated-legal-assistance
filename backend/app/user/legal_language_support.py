from typing import Literal

from fastapi import HTTPException

from app.user.gemini_service import generate_gemini_text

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


async def _translate_legal_text(
    text: str,
    source_language: str,
    target_language: str,
) -> str:
    if source_language == target_language:
        return text

    translation = await generate_gemini_text(
        (
            f"Translate only the following legal text from {source_language} "
            f"into {target_language}. Translate it faithfully without "
            "answering, summarizing, or changing the subject. The text may be "
            "a user's question; if so, translate the question as a question "
            "and do not answer it. Do not add, omit, or infer facts. If any "
            "part is unclear, preserve that uncertainty rather than replacing "
            "it with a different legal issue. Preserve personal and place "
            "names, official names of Acts and courts, case names, section "
            "and article numbers, dates, URLs, and text inside backticks or "
            "markdown links exactly as written. Return only the translation."
        ),
        text,
        max_output_tokens=2048,
    )
    if not translation or len(translation) > 5000:
        raise HTTPException(
            status_code=502,
            detail="Gemini did not return a usable translation.",
        )
    if (
        target_language != "English"
        and not contains_language_script(translation, target_language)
    ):
        raise HTTPException(
            status_code=502,
            detail=(
                f"Gemini did not return a reliable {target_language} translation. "
                "Please try again."
            ),
        )
    if (
        source_language != "English"
        and target_language == "English"
        and contains_language_script(translation, source_language)
    ):
        raise HTTPException(
            status_code=502,
            detail=(
                f"The question could not be reliably translated from "
                f"{source_language}. Please rephrase it or try again."
            ),
        )
    return translation


async def translate_legal_question_to_english(
    question: str,
    language: str,
) -> str:
    if language not in SUPPORTED_LANGUAGES:
        raise HTTPException(
            status_code=422,
            detail="Please select a supported language.",
        )
    return await _translate_legal_text(question, language, "English")


async def translate_legal_answer_to_language(
    answer: str,
    language: str,
) -> str:
    if language not in SUPPORTED_LANGUAGES:
        raise HTTPException(
            status_code=422,
            detail="Please select a supported language.",
        )
    return await _translate_legal_text(answer, "English", language)
