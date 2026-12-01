import json
from pathlib import Path

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from evaluation.evaluate_all_models import (
    _cross_validate_classifier,
    _save_candidate_model,
    _temporal_holdout,
)


def test_classifier_cross_validation_records_training_partition_only():
    train_text = [
        "find a lawyer",
        "search for an advocate",
        "need legal advice",
        "explain the legal rule",
        "book a consultation",
        "request a legal appointment",
        "find a lawyer nearby",
        "explain my legal options",
        "schedule an advocate meeting",
        "search for a family lawyer",
        "need information about law",
        "request a consultation today",
    ]
    train_labels = [
        "search",
        "search",
        "information",
        "information",
        "consultation",
        "consultation",
        "search",
        "information",
        "consultation",
        "search",
        "information",
        "consultation",
    ]
    holdout_text = ["holdout only"]
    rows = []
    model = Pipeline([
        ("tfidf", TfidfVectorizer()),
        ("classifier", LogisticRegression(max_iter=1000)),
    ])

    summary = _cross_validate_classifier(
        model, train_text, train_labels, rows, "test classifier"
    )

    assert summary["cv_source_rows"] == len(train_text)
    assert summary["cv_scope"] == "training_partition_only"
    assert summary["cv_holdout_rows_excluded"] is True
    assert len(rows) == 6
    assert all(row["cv_source_rows"] == len(train_text) for row in rows)
    assert all(
        row["cv_train_rows"] + row["cv_validation_rows"] == len(train_text)
        for row in rows
    )
    assert len(holdout_text) == 1


def test_temporal_holdout_keeps_equal_dates_in_the_same_partition():
    frame = pd.DataFrame({
        "filing_date": pd.to_datetime([
            "2021-01-01",
            "2021-01-01",
            "2021-02-01",
            "2021-03-01",
            "2021-04-01",
            "2021-04-01",
        ]),
        "target": [1, 2, 3, 4, 5, 6],
    })

    train_indices, test_indices, cutoff = _temporal_holdout(frame, "filing_date")

    assert frame.loc[train_indices, "filing_date"].max() < cutoff
    assert frame.loc[test_indices, "filing_date"].min() >= cutoff
    assert not set(train_indices).intersection(test_indices)


def test_candidate_model_sanitizes_specialization_names(tmp_path):
    result = _save_candidate_model(
        tmp_path,
        "lawyer_personal_intellectual_property_rights,_international_trade_law",
        {},
        training_rows=10,
    )

    model_path = next((tmp_path / "models").glob("*.joblib"))
    assert model_path.is_file()
    assert "," not in model_path.name
    assert result["candidate_artifact_path"].endswith(model_path.name)


def test_intent_inventory_matches_source_dataset():
    root = Path(__file__).resolve().parents[1]
    inventory = json.loads(
        (root / "datasets" / "raw" / "public_user" / "dataset_inventory.json")
        .read_text(encoding="utf-8")
    )
    intent_entry = next(
        item
        for item in inventory["datasets"]
        if item["name"] == "Public User intent-classification seed examples"
    )
    frame = pd.read_csv(
        root / "datasets" / "raw" / "public_user" / intent_entry["path"]
    )

    assert intent_entry["row_count"] == len(frame)
    assert intent_entry["label_distribution"] == frame["intent"].value_counts().to_dict()
