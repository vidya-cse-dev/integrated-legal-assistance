
import json
from pathlib import Path

import pandas as pd
from sklearn.cluster import KMeans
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

OUTPUT_DIR = BASE_DIR / "kmeans_results"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

SUMMARY_FILE = OUTPUT_DIR / "cluster_summary.csv"
REPORT_FILE = OUTPUT_DIR / "kmeans_report.json"

RANDOM_STATE = 42
N_CLUSTERS = 3


def main():
    if not DATA_FILE.exists():
        raise FileNotFoundError(f"Dataset not found: {DATA_FILE}")

    print("Loading case durations...")

    df = pd.read_csv(DATA_FILE, usecols=["duration_days"])

    # Convert to numeric and retain positive durations for this baseline.
    duration = pd.to_numeric(
        df["duration_days"], errors="coerce"
    ).dropna()

    duration = duration[duration > 0]

    if len(duration) < N_CLUSTERS:
        raise ValueError("Not enough valid records for clustering.")

    print(f"Valid positive-duration cases: {len(duration):,}")

    # Reduce right-skew while preserving duration ordering.
    transformed = pd.DataFrame({
        "log_duration": __import__("numpy").log1p(
            duration.to_numpy()
        )
    })

    scaler = StandardScaler()
    scaled_values = scaler.fit_transform(transformed)

    print("Training K-Means model...")

    model = KMeans(
        n_clusters=N_CLUSTERS,
        random_state=RANDOM_STATE,
        n_init=10,
    )

    labels = model.fit_predict(scaled_values)

    # Summarize clusters in the original day units.
    results = pd.DataFrame({
        "duration_days": duration.to_numpy(),
        "cluster": labels,
    })

    summary = results.groupby("cluster")["duration_days"].agg(
        case_count="count",
        mean_duration_days="mean",
        median_duration_days="median",
        min_duration_days="min",
        max_duration_days="max",
    ).reset_index()

    # Sort clusters by median duration for easier interpretation.
    summary = summary.sort_values(
        "median_duration_days"
    ).reset_index(drop=True)

    summary["duration_group"] = [
        f"Duration group {i + 1}"
        for i in range(len(summary))
    ]

    summary.to_csv(SUMMARY_FILE, index=False)

    report = {
        "dataset": str(DATA_FILE),
        "method": "K-Means",
        "feature_used": "log1p(duration_days), standardized",
        "clusters_requested": N_CLUSTERS,
        "random_state": RANDOM_STATE,
        "valid_positive_duration_records": int(len(duration)),
        "excluded_nonpositive_or_missing_records": int(
            len(df) - len(duration)
        ),
        "cluster_summary": [
            {
                "cluster": int(row["cluster"]),
                "duration_group": row["duration_group"],
                "case_count": int(row["case_count"]),
                "mean_duration_days": round(
                    float(row["mean_duration_days"]), 2
                ),
                "median_duration_days": float(
                    row["median_duration_days"]
                ),
                "min_duration_days": int(
                    row["min_duration_days"]
                ),
                "max_duration_days": int(
                    row["max_duration_days"]
                ),
            }
            for _, row in summary.iterrows()
        ],
        "interpretation_note": (
            "This is a baseline clustering experiment using duration "
            "alone. The groups describe duration patterns, not legal "
            "case types, case complexity, or causes of delay. Zero-day "
            "cases were excluded and should be analyzed separately."
        ),
    }

    REPORT_FILE.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print("\n=== K-MEANS CLUSTERING COMPLETE ===")
    print(summary.to_string(index=False))
    print("\nSaved outputs:")
    print(SUMMARY_FILE)
    print(REPORT_FILE)


if __name__ == "__main__":
    main()
