
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

# --------------------------------------------------
# Configuration
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent

DATA_FILE = (
    BASE_DIR
    / "cleaned"
    / "justice_2018_training_candidate.csv"
)

REPORT_FILE = (
    BASE_DIR
    / "kmeans_results"
    / "kmeans_evaluation_report.json"
)

SAMPLE_SIZE = 10_000
RANDOM_STATE = 42
N_CLUSTERS = 3


# --------------------------------------------------
# Evaluation
# --------------------------------------------------

def main():
    if not DATA_FILE.exists():
        raise FileNotFoundError(
            f"Dataset not found: {DATA_FILE}"
        )

    print("Loading duration data...")

    df = pd.read_csv(
        DATA_FILE,
        usecols=["duration_days"],
    )

    duration = pd.to_numeric(
        df["duration_days"],
        errors="coerce",
    ).dropna()

    # Use positive-duration cases for this baseline.
    duration = duration[duration > 0]

    if len(duration) < N_CLUSTERS:
        raise ValueError(
            "Not enough positive-duration records for clustering."
        )

    # Select a reproducible sample for evaluation.
    sample = duration.sample(
        n=min(SAMPLE_SIZE, len(duration)),
        random_state=RANDOM_STATE,
    )

    print(f"Evaluation sample: {len(sample):,} records")

    # Apply the same transformation used by the training script.
    values = np.log1p(
        sample.to_numpy()
    ).reshape(-1, 1)

    scaler = StandardScaler()
    scaled = scaler.fit_transform(values)

    print("Fitting K-Means model...")

    model = KMeans(
        n_clusters=N_CLUSTERS,
        random_state=RANDOM_STATE,
        n_init=10,
    )

    labels = model.fit_predict(scaled)

    # Calculate the silhouette score on the sample.
    score = silhouette_score(
        scaled,
        labels,
    )

    # Summarize cluster sizes for the evaluation sample.
    cluster_counts = pd.Series(labels).value_counts().sort_index()

    # Save evaluation results.
    report = {
        "dataset": str(DATA_FILE),
        "method": "K-Means",
        "feature": "log1p(duration_days), standardized",
        "clusters": N_CLUSTERS,
        "sample_size": int(len(sample)),
        "random_state": RANDOM_STATE,
        "silhouette_score": round(float(score), 4),
        "sample_cluster_counts": {
            str(int(cluster)): int(count)
            for cluster, count in cluster_counts.items()
        },
        "interpretation": (
            "The score measures cluster separation in the sampled "
            "one-dimensional duration data. It does not establish "
            "case complexity or explain causes of delay."
        ),
    }

    REPORT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    REPORT_FILE.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    # Display results.
    print("\n=== K-MEANS EVALUATION COMPLETE ===")
    print(f"Clusters: {N_CLUSTERS}")
    print(f"Silhouette score: {score:.4f}")

    print("\nCluster counts in evaluation sample:")
    print(cluster_counts.to_string())

    print("\nSaved evaluation report:")
    print(REPORT_FILE)


if __name__ == "__main__":
    main()
