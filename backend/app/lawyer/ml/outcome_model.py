from __future__ import annotations

from typing import Any

import pandas as pd


def analyze_outcomes(cases: pd.DataFrame) -> dict[str, Any]:
    """Report observed outcome labels without fitting a success predictor."""
    status = cases["case_status"].fillna("<missing>").astype(str)
    resolution = cases["resolution_type"].fillna("<missing>").astype(str)
    cross_tab = pd.crosstab(status, resolution, dropna=False)

    resolved = cases.loc[
        cases["case_status"].fillna("").astype(str).str.casefold().isin(
            {"disposed", "settled", "withdrawn", "closed", "completed"}
        )
    ]
    compatible_outcomes = {
        "disposed": {"disposed", "judgment"},
        "settled": {"settled"},
        "withdrawn": {"withdrawn"},
        "closed": {"disposed", "judgment", "settled", "withdrawn"},
        "completed": {"disposed", "judgment", "settled", "withdrawn"},
    }
    status_value = resolved["case_status"].astype(str).str.casefold()
    outcome_value = resolved["resolution_type"].astype(str).str.casefold()
    disagreements = sum(
        outcome not in compatible_outcomes.get(case_status, set())
        for case_status, outcome in zip(status_value, outcome_value)
    )

    return {
        "prediction_supported": False,
        "reason": (
            "Outcome prediction is disabled: source provenance is unverified, "
            "and resolved-case status and resolution labels frequently disagree. "
            "These labels are reported descriptively only."
        ),
        "resolved_rows_compared": int(len(resolved)),
        "status_resolution_disagreements": disagreements,
        "resolution_type_counts": {
            str(name): int(count)
            for name, count in resolution.value_counts().items()
        },
        "status_by_resolution": {
            str(status_label): {
                str(outcome_label): int(value)
                for outcome_label, value in row.items()
            }
            for status_label, row in cross_tab.iterrows()
        },
    }
