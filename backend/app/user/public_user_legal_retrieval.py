import json
import re
import sqlite3
import zlib
from contextlib import closing
from functools import lru_cache
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DATASET_REVISION = "2076bfec32606be71d5d86d5964678b9ee5fac9a"
MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
DATASET_SOURCE_URL = "https://huggingface.co/datasets/KanoonGPT/indian-legal-documents"
INDEX_DIRECTORY = (
    PROJECT_ROOT
    / "datasets"
    / "processed"
    / "public_user"
    / f"kanoongpt-{DATASET_REVISION}"
)


class RetrievalIndexUnavailable(RuntimeError):
    pass


@lru_cache(maxsize=1)
def load_retrieval_resources():
    manifest_path = INDEX_DIRECTORY / "index_manifest.json"
    index_path = INDEX_DIRECTORY / "legal_index.faiss"
    database_path = INDEX_DIRECTORY / "documents.sqlite3"
    for path in (manifest_path, index_path, database_path):
        if not path.is_file():
            raise RetrievalIndexUnavailable(
                "The public legal document index is unavailable. "
                "Build it with backend/scripts/build_public_user_legal_index.py."
            )

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RetrievalIndexUnavailable(
            "The public legal document index manifest could not be read."
        ) from exc
    if (
        manifest.get("dataset", {}).get("revision") != DATASET_REVISION
        or manifest.get("embedding_model", {}).get("id") != MODEL_ID
        or manifest.get("embedding_model", {}).get("revision") != MODEL_REVISION
    ):
        raise RetrievalIndexUnavailable(
            "The public legal document index versions do not match this service."
        )

    import faiss
    from sentence_transformers import SentenceTransformer

    index = faiss.read_index(str(index_path))
    if index.ntotal != manifest.get("dataset", {}).get("row_count"):
        raise RetrievalIndexUnavailable(
            "The public legal document index is incomplete."
        )
    try:
        model = SentenceTransformer(
            MODEL_ID,
            revision=MODEL_REVISION,
            device="cpu",
            local_files_only=True,
        )
    except (OSError, ValueError) as exc:
        raise RetrievalIndexUnavailable(
            "The local sentence-embedding model is unavailable. "
            "Run the public legal index build script first."
        ) from exc
    return index, model, database_path


def _relevant_excerpt(
    document_text: str,
    question: str,
    limit: int = 1800,
) -> str | None:
    folded_text = document_text.casefold()
    stop_words = {
        "about",
        "after",
        "before",
        "could",
        "does",
        "from",
        "have",
        "into",
        "legal",
        "please",
        "should",
        "that",
        "their",
        "there",
        "these",
        "they",
        "this",
        "what",
        "when",
        "where",
        "which",
        "with",
        "would",
    }
    terms = [
        term
        for term in dict.fromkeys(re.findall(r"\w{3,}", question.casefold()))
        if term not in stop_words
    ][:24]
    if not terms:
        return None

    positions = []
    term_pattern = re.compile(
        r"\b(?:" + "|".join(re.escape(term) for term in terms) + r")\b",
        re.IGNORECASE,
    )
    term_counts = dict.fromkeys(terms, 0)
    for match in term_pattern.finditer(document_text):
        term = match.group().casefold()
        if term_counts[term] < 20:
            positions.append(match.start())
            term_counts[term] += 1

    if not positions:
        return None

    best_start = max(0, positions[0] - limit // 2)
    best_score = -1
    for position in positions:
        start = max(0, min(position - limit // 2, len(document_text) - limit))
        end = min(len(document_text), start + limit)
        excerpt = folded_text[start:end]
        score = sum(excerpt.count(term) for term in terms)
        if score > best_score:
            best_start = start
            best_score = score

    excerpt = document_text[best_start : best_start + limit].strip()
    excerpt = re.sub(r"[ \t]+", " ", excerpt)
    return re.sub(r"\n{3,}", "\n\n", excerpt)


def retrieve_legal_documents(question: str, top_k: int = 5) -> list[dict]:
    index, model, database_path = load_retrieval_resources()
    import numpy as np

    query_embedding = model.encode(
        [question],
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    similarity_scores, matching_ids = index.search(
        np.asarray(query_embedding, dtype=np.float32),
        top_k,
    )
    matches = [
        (int(vector_id), float(score))
        for vector_id, score in zip(matching_ids[0], similarity_scores[0])
        if vector_id >= 0
    ]
    if not matches:
        return []

    vector_ids = [vector_id for vector_id, _ in matches]
    placeholders = ",".join("?" for _ in vector_ids)
    with closing(sqlite3.connect(database_path)) as connection:
        records = connection.execute(
            f"""
                SELECT vector_id, document_id, document_title,
                       document_type, document_jurisdiction,
                       issuing_authority, issue_date, short_description,
                       document_text_zlib
                FROM documents
                WHERE vector_id IN ({placeholders})
            """,
            vector_ids,
        ).fetchall()
    documents_by_id = {record[0]: record[1:] for record in records}

    results = []
    for vector_id, similarity_score in matches:
        record = documents_by_id.get(vector_id)
        if record is None:
            continue
        (
            document_id,
            document_title,
            document_type,
            jurisdiction,
            issuing_authority,
            issue_date,
            short_description,
            compressed_text,
        ) = record
        document_text = zlib.decompress(compressed_text).decode("utf-8")
        excerpt = _relevant_excerpt(document_text, question)
        if excerpt is None:
            continue
        results.append(
            {
                "document_id": document_id,
                "document_title": document_title,
                "document_type": document_type,
                "document_jurisdiction": jurisdiction,
                "issuing_authority": issuing_authority,
                "issue_date": issue_date,
                "short_description": short_description,
                "excerpt": excerpt,
                "cosine_similarity": similarity_score,
                "source_verified": False,
                "dataset_url": DATASET_SOURCE_URL,
            }
        )
    return results
