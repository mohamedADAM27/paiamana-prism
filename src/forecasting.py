"""
Stage 10 of the pipeline: Forecast Engine.

For a given project, forecasts cost, physical progress and likely completion date
N months ahead using trend extrapolation (linear regression on the trailing
reported history), with a confidence interval derived from residual variance.
This is intentionally a transparent statistical method (per ps.md's requirement to
benchmark against conventional statistical approaches) rather than a black box.
"""
import numpy as np
import pandas as pd


def _linear_forecast(y: np.ndarray, horizon: int):
    n = len(y)
    if n < 3:
        last = y[-1] if n else 0.0
        return np.full(horizon, last), np.full(horizon, 0.0)
    x = np.arange(n)
    coeffs = np.polyfit(x, y, 1)
    fitted = np.polyval(coeffs, x)
    resid_std = float(np.std(y - fitted))
    future_x = np.arange(n, n + horizon)
    forecast = np.polyval(coeffs, future_x)
    # widen interval with forecast distance (simple random-walk-style growth)
    ci = resid_std * np.sqrt(1 + (future_x - n + 1))
    return forecast, ci


def forecast_project(group: pd.DataFrame, horizon_months: int = 6) -> dict:
    group = group.sort_values("report_month")
    progress = group["physical_progress_pct"].ffill().bfill().fillna(0).to_numpy(dtype=float)
    expenditure = group["cumulative_expenditure_cr"].ffill().bfill().fillna(0).to_numpy(dtype=float)

    prog_fc, prog_ci = _linear_forecast(progress, horizon_months)
    exp_fc, exp_ci = _linear_forecast(expenditure, horizon_months)

    prog_fc = np.clip(prog_fc, 0, 100)
    exp_fc = np.maximum.accumulate(np.maximum(exp_fc, expenditure[-1] if len(expenditure) else 0))

    # months to reach 100% progress at current trend velocity
    recent = progress[-6:] if len(progress) >= 2 else progress
    velocity = float((recent[-1] - recent[0]) / max(len(recent) - 1, 1)) if len(recent) >= 2 else 0.0
    if velocity > 0.05:
        months_to_completion = float((100 - progress[-1]) / velocity)
    else:
        months_to_completion = float("inf")

    return dict(
        horizon_months=horizon_months,
        progress_forecast=[round(float(v), 2) for v in prog_fc],
        progress_ci=[round(float(v), 2) for v in prog_ci],
        expenditure_forecast=[round(float(v), 2) for v in exp_fc],
        expenditure_ci=[round(float(v), 2) for v in exp_ci],
        current_progress=round(float(progress[-1]), 2) if len(progress) else None,
        current_expenditure=round(float(expenditure[-1]), 2) if len(expenditure) else None,
        estimated_months_to_completion=None if np.isinf(months_to_completion) else round(months_to_completion, 1),
        velocity_pct_per_month=round(velocity, 3),
    )


if __name__ == "__main__":
    from canonical import load_canonical

    c = load_canonical()
    pid = c["project_id"].iloc[0]
    fc = forecast_project(c[c["project_id"] == pid])
    print(pid, fc)
