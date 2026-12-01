import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    precision_recall_fscore_support,
)
from sklearn.model_selection import train_test_split

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))
sys.path.insert(0, str(BACKEND_ROOT / "scripts"))

from app.user.legal_query_classifier import (  # noqa: E402
    MODEL_PATH,
    MODEL_TYPE,
    SUPPORTED_CATEGORIES,
    classify_question,
    load_classifier,
)
from train_legal_query_classifier import (  # noqa: E402
    DEFAULT_DATASET,
    RANDOM_STATE,
    TEST_SIZE,
    load_dataset,
)
from public_user_ml_visualization import (  # noqa: E402
    write_confusion_matrix_svg,
)

DEFAULT_REPORT_DIRECTORY = BACKEND_ROOT / "reports" / "public_user" / "classification"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def evaluate_classifier(
    dataset_path: Path = DEFAULT_DATASET,
    model_path: Path = MODEL_PATH,
    report_directory: Path = DEFAULT_REPORT_DIRECTORY,
) -> tuple[Path, dict]:
    questions, categories = load_dataset(dataset_path)
    x_train, x_test, y_train, y_test = train_test_split(
        questions,
        categories,
        test_size=TEST_SIZE,
        random_state=RANDOM_STATE,
        stratify=categories,
    )

    model = load_classifier()
    if model_path.resolve() != MODEL_PATH.resolve():
        raise ValueError("Evaluation must use the currently deployed classifier.")

    predictions = [
        classify_question(question)["predicted_category"]
        for question in x_test
    ]
    labels = list(SUPPORTED_CATEGORIES)
    precision, recall, f1, _ = precision_recall_fscore_support(
        y_test,
        predictions,
        labels=labels,
        zero_division=0,
    )
    model_version = sha256_file(model_path)
    dataset_version = sha256_file(dataset_path)
    evaluated_at = datetime.now(timezone.utc)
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
                "Synthetic or augmented development examples configured for evaluation; "
                "not real-world observations."
            ),
            "size": len(questions),
            "training_size": len(x_train),
            "testing_size": len(x_test),
        },
        "evaluation": {
            "method": "Stratified held-out train/test split",
            "test_fraction": TEST_SIZE,
            "random_state": RANDOM_STATE,
            "vectorizer_fitted_on_training_data_only": True,
            "intent_classifier_status": (
                "The independent intent classifier is evaluated separately in "
                "backend/reports/public_user/intent/ using a synthetic manual seed set."
            ),
        },
        "models": [
            {
                "name": MODEL_TYPE,
                "version": f"sha256:{model_version}",
                "deployment_status": "currently deployed",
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
                    "values": confusion_matrix(
                        y_test,
                        predictions,
                        labels=labels,
                    ).tolist(),
                },
            }
        ],
        "pending_evaluations": {
            "semantic_retrieval": "Pending: no labelled query-to-document relevance set is available.",
            "rag": "Pending: no verified reference answers or human-reviewed evaluation set is available.",
            "lawyer_recommendations": "Pending: no labelled or human-reviewed recommendation relevance set is available.",
            "model_comparison": "Pending: no second independently trained classification model is available for comparison.",
        },
        "limitations": [
            "Held-out results measure only a small synthetic starter dataset and do not estimate real-world performance.",
            "Keyword rules were designed after inspecting this dataset, so the combined evaluation is exploratory and is not independent validation.",
            "The classifier's probability outputs have not been calibrated and are not published as user-facing confidence.",
        ],
    }

    report_directory.mkdir(parents=True, exist_ok=True)
    filename = (
        f"classification-{evaluated_at.strftime('%Y%m%dT%H%M%S.%fZ')}-"
        f"{model_version[:12]}.json"
    )
    report_path = report_directory / filename
    with report_path.open("x", encoding="utf-8") as output:
        json.dump(report, output, indent=2, ensure_ascii=False)
        output.write("\n")
    write_confusion_matrix_svg(
        report_path.with_suffix(".svg"),
        labels,
        report["models"][0]["confusion_matrix"]["values"],
    )

    return report_path, report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate the deployed public-user classifier on a stratified holdout."
    )
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--model", type=Path, default=MODEL_PATH)
    parser.add_argument(
        "--report-directory",
        type=Path,
        default=DEFAULT_REPORT_DIRECTORY,
    )
    args = parser.parse_args()

    report_path, report = evaluate_classifier(
        dataset_path=args.dataset,
        model_path=args.model,
        report_directory=args.report_directory,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"Evaluation report saved to: {report_path}")


if __name__ == "__main__":
    main()
