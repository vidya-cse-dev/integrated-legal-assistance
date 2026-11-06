import sqlite3
import tempfile
import unittest
import zlib
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import faiss
import numpy as np

from app.user import public_user_legal_retrieval


class FixedEmbeddingModel:
    def encode(self, *_args, **_kwargs):
        return np.asarray([[1.0, 0.0]], dtype=np.float32)


class PublicUserLegalRetrievalTests(unittest.TestCase):
    def test_excerpt_is_not_returned_without_any_query_term_match(self):
        excerpt = public_user_legal_retrieval._relevant_excerpt(
            "Text about a completely unrelated matter.",
            "tenant rental deposit",
        )

        self.assertIsNone(excerpt)

    def test_retrieval_returns_excerpt_and_unverified_dataset_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "documents.sqlite3"
            document_text = (
                "Unrelated legal text. " * 200
                + "A tenant may recover a rental deposit under the applicable rules."
            )
            with closing(sqlite3.connect(database_path)) as connection:
                connection.execute("""
                    CREATE TABLE documents (
                        vector_id INTEGER PRIMARY KEY,
                        document_id TEXT NOT NULL,
                        document_title TEXT,
                        document_type TEXT,
                        document_jurisdiction TEXT,
                        issuing_authority TEXT,
                        issue_date TEXT,
                        short_description TEXT,
                        document_text_zlib BLOB NOT NULL
                    )
                """)
                connection.execute(
                    """
                        INSERT INTO documents VALUES
                            (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        0,
                        "doc-1",
                        "Rental Deposit Rules",
                        "Rules",
                        "India",
                        None,
                        None,
                        "Rules about rental deposits.",
                        zlib.compress(document_text.encode("utf-8")),
                    ),
                )
                connection.commit()

            index = faiss.IndexFlatIP(2)
            index.add(np.asarray([[1.0, 0.0]], dtype=np.float32))
            with patch.object(
                public_user_legal_retrieval,
                "load_retrieval_resources",
                return_value=(index, FixedEmbeddingModel(), database_path),
            ):
                documents = (
                    public_user_legal_retrieval.retrieve_legal_documents(
                        "tenant rental deposit recovery"
                    )
                )

        self.assertEqual(len(documents), 1)
        self.assertEqual(documents[0]["document_id"], "doc-1")
        self.assertEqual(documents[0]["cosine_similarity"], 1.0)
        self.assertIn("A tenant may recover a rental deposit", documents[0]["excerpt"])
        self.assertFalse(documents[0]["source_verified"])
        self.assertNotIn("source_url", documents[0])
        self.assertEqual(
            documents[0]["dataset_url"],
            public_user_legal_retrieval.DATASET_SOURCE_URL,
        )


if __name__ == "__main__":
    unittest.main()
