import argparse
import csv
import hashlib
import json
import os
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import joblib
from sklearn.base import clone
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    precision_recall_fscore_support,
)
from sklearn.model_selection import GridSearchCV, StratifiedKFold, train_test_split
from sklearn.pipeline import Pipeline

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.user.legal_query_classifier import (
    MODEL_PATH,
    SUPPORTED_CATEGORIES,
)

DEFAULT_DATASET = (
    PROJECT_ROOT
    / "datasets"
    / "processed"
    / "public_user"
    / "legal_query_classification_augmented.csv"
)
DEFAULT_METRICS_DIRECTORY = PROJECT_ROOT / "backend" / "reports" / "public_user" / "classification"
RANDOM_STATE = 42
TEST_SIZE = 0.25
MIN_SAMPLES_PER_CATEGORY = 4


def load_dataset(dataset_path: Path) -> tuple[list[str], list[str]]:
    if not dataset_path.is_file():
        raise FileNotFoundError(f"Training dataset not found: {dataset_path}")

    with dataset_path.open(encoding="utf-8", newline="") as dataset_file:
        reader = csv.DictReader(dataset_file)
        if not {"question", "category"}.issubset(reader.fieldnames or ()):
            raise ValueError("Dataset must contain question and category columns.")
        rows = [
            (row["question"].strip(), row["category"].strip())
            for row in reader
            if row.get("question") and row.get("category")
        ]

    rows = [(question, category) for question, category in rows if question]
    questions = [question for question, _ in rows]
    categories = [category for _, category in rows]
    unsupported_categories = set(categories) - set(SUPPORTED_CATEGORIES)
    if unsupported_categories:
        raise ValueError(
            "Dataset contains unsupported categories: "
            + ", ".join(sorted(unsupported_categories))
        )

    counts = Counter(categories)
    insufficient = {
        category: counts.get(category, 0)
        for category in SUPPORTED_CATEGORIES
        if counts[category] < MIN_SAMPLES_PER_CATEGORY
    }
    if insufficient:
        details = ", ".join(
            f"{category}={count}" for category, count in insufficient.items()
        )
        raise ValueError(
            f"Each supported category needs at least {MIN_SAMPLES_PER_CATEGORY} "
            f"examples for a stratified train/test split; found {details or 'missing labels'}."
        )

    return questions, categories


def train_and_evaluate(
    dataset_path: Path,
    model_path: Path,
    metrics_path: Path | None = None,
    *,
    overwrite: bool = False,
) -> dict:
    if model_path.exists() and not overwrite:
        raise FileExistsError(
            f"Refusing to overwrite an existing trained model: {model_path}. "
            "Use --overwrite only when you intend to replace this model."
        )
    if metrics_path is not None and metrics_path.exists():
        raise FileExistsError(
            f"Refusing to overwrite an existing training report: {metrics_path}"
        )

    questions, categories = load_dataset(dataset_path)
    try:
        dataset_name = dataset_path.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        dataset_name = str(dataset_path.resolve())

    x_train, x_test, y_train, y_test = train_test_split(
        questions,
        categories,
        test_size=TEST_SIZE,
        random_state=RANDOM_STATE,
        stratify=categories,
    )

    model = Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(
                    lowercase=True,
                    strip_accents="unicode",
                    ngram_range=(1, 2),
                    sublinear_tf=True,
                ),
            ),
            (
                "classifier",
                LogisticRegression(
                    max_iter=1000,
                    class_weight="balanced",
                    random_state=RANDOM_STATE,
                ),
            ),
        ]
    )
    cross_validation = StratifiedKFold(
        n_splits=3,
        shuffle=True,
        random_state=RANDOM_STATE,
    )
    search = GridSearchCV(
        model,
        param_grid={"classifier__C": [0.5, 1, 2, 4, 8, 16]},
        scoring="f1_macro",
        cv=cross_validation,
        n_jobs=1,
    )
    search.fit(x_train, y_train)
    evaluated_model = search.best_estimator_
    predictions = evaluated_model.predict(x_test)
    labels = list(SUPPORTED_CATEGORIES)
    precision, recall, f1, _ = precision_recall_fscore_support(
        y_test,
        predictions,
        labels=labels,
        zero_division=0,
    )
    metrics = {
        "dataset": dataset_name,
        "dataset_provenance": (
            "Deduplicated synthetic development examples; not real-world observations."
        ),
        "total_examples": len(questions),
        "training_examples": int(len(x_train)),
        "test_examples": int(len(x_test)),
        "production_model_training_examples": len(questions),
        "production_model_training_method": (
            "Hyperparameters selected using the training split only; "
            "the selected pipeline is then refit on the complete labeled dataset."
        ),
        "test_size": TEST_SIZE,
        "random_state": RANDOM_STATE,
        "cross_validation_macro_f1": float(search.best_score_),
        "best_parameters": search.best_params_,
        "accuracy": float(accuracy_score(y_test, predictions)),
        "macro_precision": float(precision.mean()),
        "macro_recall": float(recall.mean()),
        "macro_f1": float(f1.mean()),
        "classification_report": classification_report(
            y_test,
            predictions,
            labels=labels,
            zero_division=0,
            output_dict=True,
        ),
        "confusion_matrix": {
            "labels": labels,
            "values": confusion_matrix(y_test, predictions, labels=labels).tolist(),
        },
        "limitations": (
            "Held-out results measure only a small synthetic starter dataset and "
            "do not estimate real-world performance. Keyword rules were designed "
            "after inspecting this dataset, so the combined evaluation is "
            "exploratory and is not independent validation."
        ),
    }

    model_path.parent.mkdir(parents=True, exist_ok=True)
    production_model = clone(evaluated_model)
    production_model.fit(questions, categories)
    file_descriptor, temporary_model_name = tempfile.mkstemp(
        prefix=f".{model_path.name}.",
        suffix=".tmp",
        dir=model_path.parent,
    )
    os.close(file_descriptor)
    temporary_model_path = Path(temporary_model_name)
    try:
        joblib.dump(production_model, temporary_model_path)
        os.replace(temporary_model_path, model_path)
    finally:
        temporary_model_path.unlink(missing_ok=True)
    model_digest = hashlib.sha256(model_path.read_bytes()).hexdigest()
    metrics["model"] = {
        "path": str(model_path.resolve()),
        "version": f"sha256:{model_digest}",
        "type": "TF-IDF + Logistic Regression",
        "training_examples": len(questions),
    }

    if metrics_path is None:
        metrics_path = (
            DEFAULT_METRICS_DIRECTORY
            / f"training-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')}-{model_digest[:12]}.json"
        )
    if metrics_path.exists():
        raise FileExistsError(
            f"Refusing to overwrite an existing training report: {metrics_path}"
        )
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_path.write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print(json.dumps(metrics, indent=2, ensure_ascii=False))
    print(f"Model saved to: {model_path}")
    print(f"Metrics saved to: {metrics_path}")
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Train and evaluate the synthetic legal-query classifier."
    )
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--model-output", type=Path, default=MODEL_PATH)
    parser.add_argument("--metrics-output", type=Path)
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace the specified model artifact. The old model is preserved separately.",
    )
    args = parser.parse_args()
    train_and_evaluate(
        args.dataset,
        args.model_output,
        args.metrics_output,
        overwrite=args.overwrite,
    )


if __name__ == "__main__":
    main()
