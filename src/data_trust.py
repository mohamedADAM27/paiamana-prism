"""
Stage 4 of the pipeline: Data Trust Engine.

Computes, per project (using its latest available snapshot + full history):
  D1 Missingness      -- fraction of key fields missing across the project's history
  D2 Contradictions   -- count of internally inconsistent facts
  D3 Staleness        -- months since the project last reported, vs the portfolio's current month
  Consistency Audit   -- cross-field relationship checks (cost, date, progress, revision consistency)
  D5 Data Confidence Score -- composite 0-100 score combining the above
"""
import numpy as np
import pandas as pd

KEY_FIELDS = ["physical_progress_pct", "cumulative_expenditure_cr", "remarks"]


def _missingness(group: pd.DataFrame) -> float:
    return float(group[KEY_FIELDS].isna().mean().mean())


def _contradictions(group: pd.DataFrame) -> dict:
    flags = {
        "expenditure_exceeds_cost": bool((group["cumulative_expenditure_cr"] > group["revised_cost_cr"] * 1.02).any()),
        "progress_regression": bool((group.sort_values("report_month")["physical_progress_pct"].diff() < -1.0).any()),
        "revised_before_original": bool((group["revised_completion"] < group["original_completion"]).any()),
        "revised_cost_below_original": bool((group["revised_cost_cr"] < group["original_cost_cr"] * 0.98).any()),
    }
    return flags


def _staleness_months(group: pd.DataFrame, current_month: pd.Timestamp) -> int:
    last_report = group["report_month"].max()
    return int((current_month.year - last_report.year) * 12 + (current_month.month - last_report.month))


def compute_trust(canonical_df: pd.DataFrame) -> pd.DataFrame:
    current_month = canonical_df["report_month"].max()
    rows = []
    for pid, group in canonical_df.groupby("project_id"):
        group = group.sort_values("report_month")
        missing = _missingness(group)
        contradictions = _contradictions(group)
        n_contradictions = sum(contradictions.values())
        staleness = _staleness_months(group, current_month)

        # consistency audit: check expenditure grows monotonically and roughly tracks progress
        exp = group["cumulative_expenditure_cr"].ffill()
        prog = group["physical_progress_pct"].ffill()
        exp_monotonic_violation = float((exp.diff() < -0.01).mean()) if len(exp) > 1 else 0.0
        cost_progress_gap = float(abs((exp / group["revised_cost_cr"].iloc[-1] * 100) - prog).mean()) if prog.notna().any() else 0.0

        freshness_score = max(0.0, 100 - staleness * 15)
        completeness_score = (1 - missing) * 100
        consistency_score = max(0.0, 100 - n_contradictions * 20 - exp_monotonic_violation * 30)
        reporting_quality_score = max(0.0, 100 - min(cost_progress_gap, 50) * 1.2)

        confidence = float(np.clip(
            0.30 * completeness_score + 0.25 * freshness_score +
            0.25 * consistency_score + 0.20 * reporting_quality_score,
            0, 100,
        ))

        rows.append(dict(
            project_id=pid,
            missingness=round(missing, 4),
            staleness_months=staleness,
            n_contradictions=n_contradictions,
            **{f"flag_{k}": v for k, v in contradictions.items()},
            exp_monotonic_violation_rate=round(exp_monotonic_violation, 4),
            cost_progress_gap=round(cost_progress_gap, 2),
            completeness_score=round(completeness_score, 1),
            freshness_score=round(freshness_score, 1),
            consistency_score=round(consistency_score, 1),
            reporting_quality_score=round(reporting_quality_score, 1),
            data_confidence_score=round(confidence, 1),
        ))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    from canonical import load_canonical
    df = compute_trust(load_canonical())
    print(df.describe())
    print(df.sort_values("data_confidence_score").head())
