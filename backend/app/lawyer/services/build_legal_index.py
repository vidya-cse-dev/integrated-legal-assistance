from pathlib import Path
import json

import faiss
from sentence_transformers import SentenceTransformer

PROJECT_ROOT = Path(__file__).resolve().parents[3]

KNOWLEDGE_BASE = PROJECT_ROOT / "app" / "lawyer" / "knowledge_base"

INDEX_PATH = KNOWLEDGE_BASE / "legal_index.faiss"
CHUNKS_PATH = KNOWLEDGE_BASE / "legal_chunks.json"

MODEL_NAME = "all-MiniLM-L6-v2"


def main():
    pdf_path = KNOWLEDGE_BASE / "bns_2023.pdf"

    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    # Extract the legal text and split it into chunks.
    from app.lawyer.services.process_legal_docs import (
        extract_text,
        split_into_chunks,
    )

    legal_text = extract_text(pdf_path)
    chunks = split_into_chunks(legal_text)

    if not chunks:
        raise ValueError("No text chunks were extracted from the PDF.")

    print(f"Loaded {len(chunks)} legal text chunks.")
    print("Loading embedding model...")

    model = SentenceTransformer(MODEL_NAME)

    print("Creating embeddings...")
    embeddings = model.encode(
        chunks,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=True,
    )

    # FAISS uses float32 vectors.
    embeddings = embeddings.astype("float32")

    index = faiss.IndexFlatIP(embeddings.shape[1])
    index.add(embeddings)

    # Save the index and its corresponding text chunks.
    faiss.write_index(index, str(INDEX_PATH))

    with open(CHUNKS_PATH, "w", encoding="utf-8") as file:
        json.dump(chunks, file, ensure_ascii=False, indent=2)

    print("\nLegal index created successfully!")
    print(f"Total indexed chunks: {index.ntotal}")
    print(f"FAISS index: {INDEX_PATH}")
    print(f"Text chunks: {CHUNKS_PATH}")


if __name__ == "__main__":
    main()