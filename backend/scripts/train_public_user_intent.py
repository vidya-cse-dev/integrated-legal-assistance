import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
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
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))
sys.path.insert(0, str(BACKEND_ROOT / "scripts"))

from app.user.public_user_intent import (  # noqa: E402
    MODEL_PATH,
    SEED_DATASET_PATH,
    SUPPORTED_INTENTS,
    load_seed_dataset,
)
from public_user_ml_visualization import (  # noqa: E402
    write_confusion_matrix_svg,
)

DEFAULT_REPORT_DIRECTORY = BACKEND_ROOT / "reports" / "public_user" / "intent"
RANDOM_STATE = 42
TEST_SIZE = 0.25


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def train_and_evaluate(
    dataset_path: Path = SEED_DATASET_PATH,
    model_path: Path = MODEL_PATH,
    report_directory: Path = DEFAULT_REPORT_DIRECTORY,
) -> tuple[Path, dict]:
    utterances, intents = load_seed_dataset(dataset_path)
    counts = {intent: intents.count(intent) for intent in SUPPORTED_INTENTS}
    if min(counts.values()) < 4:
        raise ValueError(
            "Each intent needs at least four manually labeled examples "
            "for a stratified held-out evaluation."
        )
    if model_path.exists():
        raise FileExistsError(
            f"Refusing to overwrite an existing intent model: {model_path}"
        )

    x_train, x_test, y_train, y_test = train_test_split(
        utterances,
        intents,
        test_size=TEST_SIZE,
        random_state=RANDOM_STATE,
        stratify=intents,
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
    model.fit(x_train, y_train)
    predictions = model.predict(x_test)
    labels = list(SUPPORTED_INTENTS)
    precision, recall, f1, _ = precision_recall_fscore_support(
        y_test,
        predictions,
        labels=labels,
        zero_division=0,
    )
    evaluated_at = datetime.now(timezone.utc)

    model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, model_path)
    model_version = sha256_file(model_path)
    dataset_version = sha256_file(dataset_path)
    try:
        dataset_name = dataset_path.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        dataset_name = str(dataset_path.resolve())

    report = {
        "schema_version": 1,
        "evaluation_date": evaluated_at.isoformat(),
        "dataset": {
            "path": dataset_name,
            "version": f"sha256:{dataset_version}",
            "provenance": (
                "Manually authored and labeled synthetic intent seed examples; "
                "not real user data."
            ),
            "size": len(utterances),
            "training_size": len(x_train),
            "testing_size": len(x_test),
            "label_distribution": counts,
        },
        "evaluation": {
            "method": "Stratified held-out train/test split",
            "test_fraction": TEST_SIZE,
            "random_state": RANDOM_STATE,
            "vectorizer_fitted_on_training_data_only": True,
            "probability_calibration": "Not performed; no confidence is returned.",
        },
        "model": {
            "name": "TF-IDF + Logistic Regression",
            "version": f"sha256:{model_version}",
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
        },
        "limitations": [
            "This small manually authored seed set does not establish real-world intent-classification performance.",
            "The model is experimental and should provide navigation suggestions, not make consequential decisions.",
        ],
        "pending_evaluations": {
            "semantic_retrieval": "Pending: no labeled query-to-document relevance set is available.",
            "rag": "Pending: verified reference answers and a running Ollama evaluation environment are unavailable.",
            "lawyer_recommendations": "Pending: no labeled or human-reviewed recommendation relevance set is available.",
            "legal_query_categories": "Pending improvement: the available classification seed data is synthetic and does not establish real-world performance.",
        },
    }

    report_directory.mkdir(parents=True, exist_ok=True)
    report_path = report_directory / (
        f"intent-{evaluated_at.strftime('%Y%m%dT%H%M%S.%fZ')}-"
        f"{model_version[:12]}.json"
    )
    with report_path.open("x", encoding="utf-8") as output:
        json.dump(report, output, indent=2, ensure_ascii=False)
        output.write("\n")
    write_confusion_matrix_svg(
        report_path.with_suffix(".svg"),
        labels,
        report["model"]["confusion_matrix"]["values"],
    )

    return report_path, report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Train and evaluate the experimental public-user intent classifier."
    )
    parser.add_argument("--dataset", type=Path, default=SEED_DATASET_PATH)
    parser.add_argument("--model-output", type=Path, default=MODEL_PATH)
    parser.add_argument(
        "--report-directory",
        type=Path,
        default=DEFAULT_REPORT_DIRECTORY,
    )
    args = parser.parse_args()

    report_path, report = train_and_evaluate(
        dataset_path=args.dataset,
        model_path=args.model_output,
        report_directory=args.report_directory,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"Model saved to: {args.model_output}")
    print(f"Evaluation report saved to: {report_path}")


if __name__ == "__main__":
    main()
