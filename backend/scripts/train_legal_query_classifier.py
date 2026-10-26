import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

import joblib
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

DEFAULT_DATASET = PROJECT_ROOT / "datasets" / "legal_query_classification.csv"
DEFAULT_METRICS = PROJECT_ROOT / "backend" / "reports" / "legal_query_classifier_metrics.json"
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


def train_and_evaluate(dataset_path: Path, model_path: Path, metrics_path: Path) -> dict:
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
    model = search.best_estimator_
    predictions = model.predict(x_test)
    labels = list(SUPPORTED_CATEGORIES)
    precision, recall, f1, _ = precision_recall_fscore_support(
        y_test,
        predictions,
        labels=labels,
        zero_division=0,
    )
    metrics = {
        "dataset": dataset_name,
        "dataset_provenance": "Synthetic starter examples; not real-world observations.",
        "total_examples": len(questions),
        "training_examples": int(len(x_train)),
        "test_examples": int(len(x_test)),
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
            "do not estimate real-world performance."
        ),
    }

    model_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, model_path)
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
    parser.add_argument("--metrics-output", type=Path, default=DEFAULT_METRICS)
    args = parser.parse_args()
    train_and_evaluate(args.dataset, args.model_output, args.metrics_output)


if __name__ == "__main__":
    main()
