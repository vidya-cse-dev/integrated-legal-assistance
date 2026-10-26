
import json
import os
import re
from pathlib import Path

import faiss
import requests
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer


# ============================================================
# CONFIGURATION
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[3]

load_dotenv(PROJECT_ROOT / ".env")

KNOWLEDGE_BASE_DIR = PROJECT_ROOT / "app" / "lawyer" / "knowledge_base"

INDEX_PATH = KNOWLEDGE_BASE_DIR / "legal_index.faiss"
CHUNKS_PATH = KNOWLEDGE_BASE_DIR / "legal_chunks.json"

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = "openai/gpt-oss-120b"
EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

TOP_K = 5

embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)


# ============================================================
# LOAD KNOWLEDGE BASE
# ============================================================

def load_knowledge_base():
    if not INDEX_PATH.exists():
        raise FileNotFoundError(f"FAISS index not found: {INDEX_PATH}")

    if not CHUNKS_PATH.exists():
        raise FileNotFoundError(f"Legal chunks not found: {CHUNKS_PATH}")

    index = faiss.read_index(str(INDEX_PATH))

    with open(CHUNKS_PATH, "r", encoding="utf-8") as file:
        chunks = json.load(file)

    if not isinstance(chunks, list):
        raise ValueError("legal_chunks.json must contain a list.")

    if index.ntotal != len(chunks):
        raise ValueError(
            f"FAISS index contains {index.ntotal} vectors, "
            f"but legal_chunks.json contains {len(chunks)} chunks. "
            "Rebuild the index and chunks together."
        )

    return index, chunks


# ============================================================
# CHUNK HELPERS
# ============================================================

def get_chunk_text(chunk):
    if isinstance(chunk, str):
        return chunk

    if not isinstance(chunk, dict):
        return str(chunk)

    for key in ("text", "content", "chunk_text", "page_content"):
        value = chunk.get(key)

        if isinstance(value, str) and value.strip():
            return value

    return json.dumps(chunk, ensure_ascii=False)


def get_chunk_metadata(chunk):
    if not isinstance(chunk, dict):
        return {}

    metadata = chunk.get("metadata", {})
    return metadata if isinstance(metadata, dict) else {}


def get_source_label(chunk, index=None):
    metadata = get_chunk_metadata(chunk)

    source = (
        metadata.get("source")
        or metadata.get("file_name")
        or metadata.get("filename")
        or metadata.get("document")
        or "BNS 2023 knowledge base"
    )

    page = (
        metadata.get("page")
        or metadata.get("page_number")
        or metadata.get("page_num")
    )

    section = metadata.get("section") or metadata.get("section_number")

    parts = [str(source)]

    if section is not None:
        parts.append(f"Section {section}")

    if page is not None:
        parts.append(f"Page {page}")

    if index is not None:
        parts.append(f"Chunk {index}")

    return " | ".join(parts)


# ============================================================
# TOPIC DETECTION
# ============================================================

def detect_legal_topic(question):
    text = question.lower()

    snatching_terms = [
        "snatch",
        "snatched",
        "snatching",
        "grabbed from hand",
        "grabbed my phone",
        "grabbed the phone",
    ]

    robbery_terms = [
        "robbery",
        "robbed",
    ]

    theft_terms = [
        "theft",
        "stolen",
        "stole",
        "stealing",
        "taken from my bag",
        "taken from the bag",
        "phone was taken",
        "mobile was taken",
        "pickpocket",
        "pick-pocket",
        "removed the phone",
        "missing phone",
    ]

    if any(term in text for term in snatching_terms):
        return "snatching"

    if any(term in text for term in robbery_terms):
        return "robbery"

    if any(term in text for term in theft_terms):
        return "theft"

    return "general"


def legal_reference_guidance(topic):
    guidance = {
        "theft": """
Prioritize Bharatiya Nyaya Sanhita, 2023 Section 303.
Use the actual statutory definition supplied in the legal context.
Assess the reported facts without assuming guilt.
""",
        "snatching": """
Consider BNS Section 304 if the reported facts support examining
the statutory definition of snatching. Do not classify the incident
based on keywords alone.
""",
        "robbery": """
Consider BNS Section 309 only if the reported facts support examining
the statutory definition of robbery. Assess force, threats, and other
relevant circumstances.
""",
        "general": """
Identify potentially relevant legal issues from the reported facts.
Use only statutory references supported by the retrieved context.
""",
    }

    return guidance.get(topic, guidance["general"])


# ============================================================
# SECTION 303 DEFINITION DETECTION
# ============================================================

def normalize_text(text):
    """Normalize PDF-extracted text for reliable matching."""
    text = text.lower()

    replacements = {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u00a0": " ",
        "\u00ad": "",
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "-",
    }

    for old, new in replacements.items():
        text = text.replace(old, new)

    # Join words split by a line-break hyphen in extracted PDF text.
    text = re.sub(r"(?<=\w)-\s+(?=\w)", "", text)

    # Normalize repeated whitespace.
    text = re.sub(r"\s+", " ", text).strip()

    return text


def is_section_303_theft_definition(chunk):
    text = normalize_text(get_chunk_text(chunk))

    # Recognize a Section 303 heading without relying on one
    # exact punctuation style.
    has_heading = bool(
        re.search(
            r"(?:section\s*)?303\s*[.\-:—]?\s*theft\b",
            text
        )
    ) or "section 303" in text

    # Check for the operative definition rather than a table
    # of contents that only mentions the section title.
    has_dishonesty = "dishonestly" in text
    has_movable_property = "movable property" in text

    has_no_consent = (
        "without that person's consent" in text
        or "without the person's consent" in text
        or "without a person's consent" in text
        or "without the consent" in text
        or "without consent" in text
    )

    has_possession_or_movement = (
        "possession of any person" in text
        or "moves that property" in text
        or "moves the property" in text
    )

    return (
        has_heading
        and has_dishonesty
        and has_movable_property
        and has_no_consent
        and has_possession_or_movement
    )


def find_section_303_chunks(chunks):
    return [
        (i, chunk)
        for i, chunk in enumerate(chunks)
        if is_section_303_theft_definition(chunk)
    ]


# ============================================================
# RETRIEVAL
# ============================================================

def retrieve_legal_context(question, index, chunks, top_k=TOP_K):
    topic = detect_legal_topic(question)

    query_additions = {
        "theft": (
            " Bharatiya Nyaya Sanhita 2023 Section 303 theft "
            "dishonestly movable property possession consent definition."
        ),
        "snatching": (
            " Bharatiya Nyaya Sanhita 2023 Section 304 snatching."
        ),
        "robbery": (
            " Bharatiya Nyaya Sanhita 2023 Section 309 robbery."
        ),
    }

    query = question + query_additions.get(topic, "")

    query_embedding = embedding_model.encode(
        [query],
        convert_to_numpy=True,
        normalize_embeddings=True,
    ).astype("float32")

    search_count = min(max(top_k * 8, top_k), index.ntotal)

    distances, indices = index.search(query_embedding, search_count)

    retrieved = []
    seen = set()

    for score, chunk_index in zip(distances[0], indices[0]):
        chunk_index = int(chunk_index)

        if chunk_index < 0 or chunk_index >= len(chunks):
            continue

        if chunk_index in seen:
            continue

        seen.add(chunk_index)

        retrieved.append({
            "index": chunk_index,
            "chunk": chunks[chunk_index],
            "score": float(score),
        })

    # Prioritize the actual Section 303 definition for theft cases.
    if topic == "theft":
        matches = find_section_303_chunks(chunks)

        if matches:
            definition_index, definition_chunk = matches[0]

            retrieved = [
                item
                for item in retrieved
                if item["index"] != definition_index
            ]

            retrieved.insert(0, {
                "index": definition_index,
                "chunk": definition_chunk,
                "score": None,
            })

    return retrieved[:top_k], topic


# ============================================================
# CONTEXT FORMATTING
# ============================================================

def format_legal_context(retrieved):
    if not retrieved:
        return "No relevant legal text was retrieved."

    parts = []

    for item in retrieved:
        chunk_index = item["index"]
        chunk = item["chunk"]
        text = get_chunk_text(chunk)

        if is_section_303_theft_definition(chunk):
            heading = (
                "VERIFIED MATCH CANDIDATE: BNS SECTION 303 THEFT "
                "STATUTORY DEFINITION"
            )
        else:
            heading = "RETRIEVED LEGAL SOURCE"

        parts.append(
            f"{heading}\n"
            f"Source: {get_source_label(chunk, chunk_index)}\n"
            f"Legal text:\n{text}"
        )

    return "\n\n---\n\n".join(parts)


# ============================================================
# CASE ANALYSIS
# ============================================================

def analyse_case(question):
    if not isinstance(question, str) or not question.strip():
        raise ValueError("Please provide a valid case description.")

    if not GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY is missing from the backend .env file.")

    index, chunks = load_knowledge_base()

    retrieved, topic = retrieve_legal_context(
        question=question,
        index=index,
        chunks=chunks,
        top_k=TOP_K,
    )

    legal_context = format_legal_context(retrieved)
    topic_guidance = legal_reference_guidance(topic)

    section_303_found = any(
        is_section_303_theft_definition(item["chunk"])
        for item in retrieved
    )

    if topic == "theft" and section_303_found:
        definition_instruction = """
The supplied context includes a chunk matching the Section 303
statutory definition. Read that text carefully and use its wording
accurately. Do not say the definition is missing. Do not invent
additional wording beyond the supplied text.
"""
    elif topic == "theft":
        definition_instruction = """
The retrieved context does not contain a chunk that passed the
Section 303 definition check. Do not invent or quote the definition.
Explain that the statutory text needs verification.
"""
    else:
        definition_instruction = """
Use the retrieved legal text relevant to the facts. Do not invent
statutory wording or claim that an unprovided provision was retrieved.
"""

    system_prompt = """
You are a legal information assistant helping with preliminary
case analysis under Indian law.

Use the supplied knowledge-base context as the primary source
for statutory definitions and legal references.

STRICT RULES:

1. Never invent statutory wording, legal provisions, case citations,
   source details, or page numbers.

2. Distinguish reported allegations from established facts.

3. For theft, examine BNS Section 303. For snatching, examine
   BNS Section 304. Consider BNS Section 309 for robbery only
   where the reported facts support it.

4. Do not conclude that an offence definitely occurred when
   important facts remain unknown.

5. If the actual statutory definition is supplied, use it accurately.
   Never claim it is missing when it is present.

6. Do not introduce BNS Sections 112, 113, 317, or other additional
   offences unless the specific facts and supplied legal context
   make them relevant.

7. Do not mention irrelevant provisions merely to explain why
   they do not apply.

8. Recommend practical, lawful evidence-gathering steps relevant
   to the incident. For a stolen mobile phone, consider the make,
   model, IMEI, proof of ownership, incident details, CCTV,
   witnesses, and a police complaint or FIR where applicable.

9. Recommend call-detail records, digital forensics, or expert
   assistance only when justified and pursued lawfully.

10. Do not guarantee phone recovery or suspect identification.

11. Avoid repetition. Keep the response concise, structured,
    and actionable.

Use this output format:

### 1. Case Summary
Brief summary of the reported incident.

### 2. Relevant Legal Provision
Explain the potentially relevant provision using the supplied text.

### 3. Facts to Investigate
List the most important questions for the lawyer.

### 4. Evidence to Collect
List relevant evidence and its purpose.

### 5. Recommended Next Steps
Give practical, lawful steps.

### 6. Limitations
Briefly explain important unknown facts or legal uncertainties.

This is preliminary legal information, not a substitute for
advice from a qualified lawyer.
"""

    user_prompt = f"""
CASE DESCRIPTION:
{question}

DETECTED TOPIC:
{topic}

TOPIC GUIDANCE:
{topic_guidance}

SECTION 303 RETRIEVAL STATUS:
{"A Section 303 definition candidate was found and included in the context." if section_303_found else "No Section 303 definition candidate passed the current detection rules."}

INSTRUCTIONS FOR THE STATUTORY DEFINITION:
{definition_instruction}

RETRIEVED LEGAL CONTEXT:
{legal_context}

Analyse the case using the required output format.
Use only legal text and sources supported by the supplied context.
Do not introduce unrelated offences.
"""

    api_url = "https://api.groq.com/openai/v1/chat/completions"

    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": GROQ_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.2,
        "max_completion_tokens": 1800,
    }

    try:
        response = requests.post(
            api_url,
            headers=headers,
            json=payload,
            timeout=90,
        )

        response.raise_for_status()
        result = response.json()

        analysis = (
            result.get("choices", [{}])[0]
            .get("message", {})
            .get("content", "")
        )

        if not analysis:
            raise RuntimeError("Groq returned an empty analysis.")

    except requests.exceptions.Timeout as exc:
        raise RuntimeError(
            "The legal analysis request timed out. Please try again."
        ) from exc

    except requests.exceptions.HTTPError as exc:
        details = response.text[:1000]

        raise RuntimeError(
            f"Groq API error ({response.status_code}): {details}"
        ) from exc

    except requests.exceptions.RequestException as exc:
        raise RuntimeError(
            f"Could not connect to Groq: {exc}"
        ) from exc

    sources = [
        {
            "source": get_source_label(
                item["chunk"],
                item["index"],
            ),
            "chunk_id": item["index"],
            "relevance_score": item["score"],
        }
        for item in retrieved
    ]

    return {
        "analysis": analysis,
        "sources": sources,
    }


def analyze_case(question):
    """Compatibility alias for callers using American spelling."""
    return analyse_case(question)
