from pathlib import Path
import json

import faiss
from sentence_transformers import SentenceTransformer

PROJECT_ROOT = Path(__file__).resolve().parents[3]
KNOWLEDGE_BASE = PROJECT_ROOT / "app" / "lawyer" / "knowledge_base"

INDEX_PATH = KNOWLEDGE_BASE / "legal_index.faiss"
CHUNKS_PATH = KNOWLEDGE_BASE / "legal_chunks.json"

MODEL_NAME = "all-MiniLM-L6-v2"


def search_legal_documents(query, top_k=3):
    model = SentenceTransformer(MODEL_NAME)
    index = faiss.read_index(str(INDEX_PATH))

    with open(CHUNKS_PATH, "r", encoding="utf-8") as file:
        chunks = json.load(file)

    query_embedding = model.encode(
        [query],
        convert_to_numpy=True,
        normalize_embeddings=True,
    ).astype("float32")

    scores, indices = index.search(query_embedding, top_k)

    results = []
    for score, idx in zip(scores[0], indices[0]):
        if idx != -1:
            results.append({
                "score": float(score),
                "text": chunks[idx],
            })

    return results


if __name__ == "__main__":
    query = input("Enter a legal query: ")

    results = search_legal_documents(query)

    print("\n--- Retrieved Legal Text ---\n")

    for number, result in enumerate(results, start=1):
        print(f"Result {number} | Similarity: {result['score']:.4f}")
        print(result["text"][:1000])
        print("\n" + "-" * 60 + "\n")