"""
Stage 5 of the pipeline: Project State Engine.

Derives, per project, the three state blocks feeding the Risk Engine:
  Cost State      -- cost growth %, revision count, expenditure ratio
  Schedule State  -- target slippage (months), date-revision count
  Execution State -- physical progress, progress velocity, completion gap
"""
import numpy as np
import pandas as pd


def compute_state(canonical_df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for pid, group in canonical_df.groupby("project_id"):
        group = group.sort_values("report_month")
        last = group.iloc[-1]

        original_cost = last["original_cost_cr"]
        revised_cost = last["revised_cost_cr"]
        cost_growth_pct = (revised_cost - original_cost) / original_cost * 100 if original_cost else 0.0

        target_completion = last["target_completion"]
        revised_completion = last["revised_completion"]
        slippage_months = (revised_completion.year - target_completion.year) * 12 + \
                           (revised_completion.month - target_completion.month)

        progress = group["physical_progress_pct"].ffill()
        latest_progress = float(progress.iloc[-1]) if progress.notna().any() else np.nan

        # progress velocity = avg %/month over trailing 6 reported months
        recent = progress.tail(6)
        if len(recent) >= 2 and recent.notna().sum() >= 2:
            velocity = float((recent.iloc[-1] - recent.iloc[0]) / max(len(recent) - 1, 1))
        else:
            velocity = 0.0

        start = last["start_date"]
        elapsed_months = max((last["report_month"].year - start.year) * 12 +
                              (last["report_month"].month - start.month), 1)
        planned_months = max((target_completion.year - start.year) * 12 +
                              (target_completion.month - start.month), 1)
        expected_progress = min(100.0, 100.0 * elapsed_months / planned_months)
        completion_gap = expected_progress - latest_progress if not np.isnan(latest_progress) else np.nan

        expenditure = group["cumulative_expenditure_cr"].ffill().iloc[-1] if group["cumulative_expenditure_cr"].notna().any() else np.nan
        expenditure_ratio = expenditure / revised_cost * 100 if revised_cost else np.nan

        rows.append(dict(
            project_id=pid,
            original_cost_cr=original_cost, revised_cost_cr=revised_cost,
            cost_growth_pct=round(cost_growth_pct, 2),
            revision_count=int(last["revision_count"]),
            expenditure_cr=expenditure, expenditure_ratio_pct=round(expenditure_ratio, 2) if pd.notna(expenditure_ratio) else np.nan,
            target_completion=target_completion, revised_completion=revised_completion,
            schedule_slippage_months=int(slippage_months),
            physical_progress_pct=round(latest_progress, 2) if pd.notna(latest_progress) else np.nan,
            progress_velocity_pct_per_month=round(velocity, 3),
            expected_progress_pct=round(expected_progress, 2),
            completion_gap_pct=round(completion_gap, 2) if pd.notna(completion_gap) else np.nan,
            elapsed_months=elapsed_months, planned_months=planned_months,
            status=last["status"], ministry=last["ministry"], sector=last["sector"],
            state=last["state"], archetype=last["archetype"],
        ))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    from canonical import load_canonical
    df = compute_state(load_canonical())
    print(df.describe(include=[float, int]))
