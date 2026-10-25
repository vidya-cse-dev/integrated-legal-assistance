
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

# --------------------------------------------------
# Configuration
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent

SUMMARY_FILE = (
    BASE_DIR / "kmeans_results" / "cluster_summary.csv"
)

OUTPUT_FILE = (
    BASE_DIR / "kmeans_results" / "cluster_distribution.png"
)


def main():
    if not SUMMARY_FILE.exists():
        raise FileNotFoundError(
            f"Cluster summary not found: {SUMMARY_FILE}"
        )

    print("Loading K-Means cluster summary...")

    df = pd.read_csv(SUMMARY_FILE)

    required_columns = ["duration_group", "case_count"]
    missing = [
        column for column in required_columns
        if column not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Missing required columns: {missing}"
        )

    df = df.sort_values("median_duration_days")

    # Create the bar chart.
    fig, ax = plt.subplots(figsize=(9, 5))

    bars = ax.bar(
        df["duration_group"],
        df["case_count"],
    )

    ax.set_title("K-Means: Case Distribution by Duration Group")
    ax.set_xlabel("Duration Group")
    ax.set_ylabel("Number of Cases")
    ax.grid(axis="y", linestyle="--", alpha=0.3)

    # Display case counts above the bars.
    ax.bar_label(
        bars,
        labels=[f"{int(value):,}" for value in df["case_count"]],
        padding=3,
    )

    fig.tight_layout()
    fig.savefig(OUTPUT_FILE, dpi=150, bbox_inches="tight")
    plt.close(fig)

    print("\n=== K-MEANS VISUALIZATION COMPLETE ===")
    print(f"Chart saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
