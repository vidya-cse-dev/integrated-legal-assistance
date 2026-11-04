import argparse
import hashlib
import json
import sqlite3
import tempfile
import zlib
from contextlib import closing
from pathlib import Path

import faiss
import numpy as np
import pyarrow.parquet as pq
from sentence_transformers import SentenceTransformer

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIRECTORY = PROJECT_ROOT / "datasets" / "raw" / "public_user"
INVENTORY_PATH = RAW_DIRECTORY / "dataset_inventory.json"
MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
DOCUMENT_COLUMNS = [
    "doc_id",
    "document_title",
    "document_type",
    "document_jurisdiction",
    "issuing_authority",
    "issue_date",
    "short_description",
    "text",
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_dataset(dataset: dict, raw_directory: Path) -> list[Path]:
    shards = []
    for file_record in dataset["files"]:
        shard_path = raw_directory / file_record["path"]
        if not shard_path.is_file():
            raise FileNotFoundError(f"Dataset shard is missing: {shard_path}")
        if sha256_file(shard_path) != file_record["sha256"]:
            raise ValueError(f"Dataset checksum mismatch: {shard_path}")
        shards.append(shard_path)
    return shards


def build_embedding_text(row: dict) -> str:
    sections = (
        ("Title", row.get("document_title")),
        ("Type", row.get("document_type")),
        ("Jurisdiction", row.get("document_jurisdiction")),
        ("Authority", row.get("issuing_authority")),
        ("Description", row.get("short_description")),
        ("Document text", (row.get("text") or "")[:1600]),
    )
    return "\n".join(
        f"{label}: {value.strip()}"
        for label, value in sections
        if isinstance(value, str) and value.strip()
    )


def build_index(
    output_root: Path,
    batch_size: int = 64,
    model_id: str = MODEL_ID,
    model_revision: str = MODEL_REVISION,
) -> Path:
    inventory = json.loads(INVENTORY_PATH.read_text(encoding="utf-8"))
    dataset = next(
        item
        for item in inventory["datasets"]
        if item["name"] == "KanoonGPT Indian Legal Documents"
    )
    raw_directory = RAW_DIRECTORY
    shard_paths = verify_dataset(dataset, raw_directory)
    dataset_revision = dataset["revision"]
    output_directory = (
        output_root / f"kanoongpt-{dataset_revision}"
    )
    if output_directory.exists():
        raise FileExistsError(
            f"Refusing to overwrite an existing index: {output_directory}"
        )
    output_root.mkdir(parents=True, exist_ok=True)

    model = SentenceTransformer(
        model_id,
        revision=model_revision,
        device="cpu",
    )
    model.max_seq_length = 256
    index = None
    document_count = 0

    with tempfile.TemporaryDirectory(
        prefix=".public-user-index-",
        dir=output_root,
    ) as staging_name:
        staging = Path(staging_name)
        database_path = staging / "documents.sqlite3"
        with closing(sqlite3.connect(database_path)) as connection:
            connection.execute("""
                CREATE TABLE documents (
                    vector_id INTEGER PRIMARY KEY,
                    document_id TEXT NOT NULL UNIQUE,
                    document_title TEXT,
                    document_type TEXT,
                    document_jurisdiction TEXT,
                    issuing_authority TEXT,
                    issue_date TEXT,
                    short_description TEXT,
                    document_text_zlib BLOB NOT NULL
                )
            """)
            connection.commit()

            for shard_path in shard_paths:
                parquet_file = pq.ParquetFile(shard_path)
                for batch in parquet_file.iter_batches(
                    columns=DOCUMENT_COLUMNS,
                    batch_size=batch_size,
                ):
                    rows = batch.to_pylist()
                    if not rows:
                        continue

                    embedding_texts = [build_embedding_text(row) for row in rows]
                    embeddings = model.encode(
                        embedding_texts,
                        batch_size=batch_size,
                        convert_to_numpy=True,
                        normalize_embeddings=True,
                        show_progress_bar=False,
                    )
                    embeddings = np.asarray(embeddings, dtype=np.float32)
                    if index is None:
                        index = faiss.IndexFlatIP(embeddings.shape[1])
                    index.add(embeddings)

                    records = []
                    for row in rows:
                        document_id = row.get("doc_id")
                        document_text = row.get("text")
                        if not isinstance(document_id, str) or not document_id:
                            raise ValueError("A corpus row has no document identifier.")
                        if not isinstance(document_text, str) or not document_text.strip():
                            raise ValueError(
                                f"Document {document_id} has no searchable text."
                            )
                        records.append(
                            (
                                document_count,
                                document_id,
                                row.get("document_title"),
                                row.get("document_type"),
                                row.get("document_jurisdiction"),
                                row.get("issuing_authority"),
                                row.get("issue_date"),
                                row.get("short_description"),
                                zlib.compress(
                                    document_text.encode("utf-8"),
                                    level=6,
                                ),
                            )
                        )
                        document_count += 1
                    connection.executemany(
                        """
                            INSERT INTO documents (
                                vector_id, document_id, document_title,
                                document_type, document_jurisdiction,
                                issuing_authority, issue_date,
                                short_description, document_text_zlib
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        records,
                    )
                    connection.commit()
                    if (
                        document_count % (batch_size * 10) < len(rows)
                        or document_count == dataset["row_count"]
                    ):
                        print(
                            f"Indexed {document_count} of "
                            f"{dataset['row_count']} documents.",
                            flush=True,
                        )

        if index is None or document_count != dataset["row_count"]:
            raise ValueError(
                "Processed document count does not match the dataset inventory."
            )

        faiss.write_index(index, str(staging / "legal_index.faiss"))
        manifest = {
            "schema_version": 1,
            "dataset": {
                "name": dataset["name"],
                "revision": dataset_revision,
                "row_count": document_count,
                "license": dataset["license"],
                "source_url": dataset["source_url"],
            },
            "embedding_model": {
                "id": model_id,
                "revision": model_revision,
                "source_url": (
                    "https://huggingface.co/sentence-transformers/"
                    "all-MiniLM-L6-v2"
                ),
                "license": "Apache-2.0",
                "dimension": index.d,
                "similarity": "cosine similarity over normalized embeddings",
                "max_sequence_length": model.max_seq_length,
                "language": "English",
            },
            "processing": (
                "All unique, non-empty corpus records are stored in the "
                "processed SQLite dataset with original document text "
                "preserved and compressed. No rows were removed."
            ),
            "retrieval_limitations": [
                "One embedding represents each document using its metadata, description, and initial text; later sections are not independently embedded.",
                "Returned excerpts are selected from the full document text after retrieval.",
                "The dataset does not provide original legal-source URLs or scraping provenance; records are not verified official citations.",
            ],
        }
        (staging / "index_manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        staging.rename(output_directory)

    return output_directory


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build the local public-user legal document retrieval index."
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=PROJECT_ROOT / "datasets" / "processed" / "public_user",
    )
    parser.add_argument("--batch-size", type=int, default=64)
    args = parser.parse_args()
    if args.batch_size < 1:
        parser.error("--batch-size must be positive.")
    output_directory = build_index(
        output_root=args.output_root.resolve(),
        batch_size=args.batch_size,
    )
    print(f"Processed legal document index: {output_directory}")


if __name__ == "__main__":
    main()
