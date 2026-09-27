"""
Stage 7 (Trajectory Intelligence) + Stage 8 (Early Warning Engine).

For each project, looks at the trend of its risk score over its reported history
(recomputing risk at each historical cutoff using the already-trained bundles) to
classify direction of movement, and raises early-warning flags with a lead-time
horizon when a project is deteriorating rapidly.
"""
import numpy as np
import pandas as pd

from risk_engine import build_training_frame


def compute_risk_history(canonical_df: pd.DataFrame, trust_df: pd.DataFrame, bundles: dict,
                          fractions=(0.3, 0.5, 0.7, 0.85, 1.0)) -> pd.DataFrame:
    """Recompute composite risk score at several points in each project's life."""
    frames = []
    for frac in fractions:
        snap = build_training_frame(canonical_df, trust_df, cutoff_frac=frac)
        snap["cost_risk_score"] = bundles["cost"].predict_proba(snap)
        snap["schedule_risk_score"] = bundles["schedule"].predict_proba(snap)
        snap["execution_risk_score"] = bundles["execution"].predict_proba(snap)
        snap["composite_risk_score"] = snap[["cost_risk_score", "schedule_risk_score", "execution_risk_score"]].mean(axis=1)
        snap["life_fraction"] = frac
        frames.append(snap[["project_id", "life_fraction", "composite_risk_score"]])
    return pd.concat(frames, ignore_index=True)


def classify_trajectory(risk_history: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for pid, group in risk_history.groupby("project_id"):
        group = group.sort_values("life_fraction")
        scores = group["composite_risk_score"].values
        x = group["life_fraction"].values
        if len(scores) >= 2:
            slope = float(np.polyfit(x, scores, 1)[0])
        else:
            slope = 0.0
        current = float(scores[-1])
        recent_accel = float(scores[-1] - scores[-2]) if len(scores) >= 2 else 0.0

        if slope > 0.25 and recent_accel > 0.08:
            label = "Rapidly Deteriorating"
        elif slope > 0.08:
            label = "Deteriorating"
        elif slope < -0.08:
            label = "Improving"
        else:
            label = "Stable"

        rows.append(dict(
            project_id=pid, current_risk_level=round(current, 3),
            risk_velocity=round(slope, 4), recent_acceleration=round(recent_accel, 4),
            trajectory=label,
        ))
    return pd.DataFrame(rows)


def early_warnings(trajectory_df: pd.DataFrame, scored_df: pd.DataFrame) -> pd.DataFrame:
    """Stage 8: raise 3/6/12-month horizon warnings for deteriorating high-risk projects."""
    merged = trajectory_df.merge(
        scored_df[["project_id", "cost_risk_score", "schedule_risk_score", "execution_risk_score",
                   "composite_risk_score", "rag_status"]],
        on="project_id", how="left",
    )

    def horizon(row):
        if row["trajectory"] == "Rapidly Deteriorating" and row["composite_risk_score"] > 0.5:
            return "3-month"
        if row["trajectory"] in ("Rapidly Deteriorating", "Deteriorating") and row["composite_risk_score"] > 0.4:
            return "6-month"
        if row["trajectory"] == "Deteriorating":
            return "12-month"
        return None

    def warning_type(row):
        drivers = []
        if row["cost_risk_score"] > 0.5:
            drivers.append("cost overrun")
        if row["schedule_risk_score"] > 0.5:
            drivers.append("schedule slippage")
        if row["execution_risk_score"] > 0.5:
            drivers.append("implementation stall")
        return ", ".join(drivers) if drivers else "general risk elevation"

    merged["warning_horizon"] = merged.apply(horizon, axis=1)
    merged["warning_type"] = merged.apply(warning_type, axis=1)
    alerts = merged[merged["warning_horizon"].notna()].copy()
    alerts = alerts.sort_values("composite_risk_score", ascending=False)
    return alerts


if __name__ == "__main__":
    from canonical import load_canonical
    from data_trust import compute_trust
    from risk_engine import train_all_risk_models, score_current_projects

    c = load_canonical()
    t = compute_trust(c)
    bundles = train_all_risk_models(build_training_frame(c, t, cutoff_frac=0.4))
    scored = score_current_projects(c, t, bundles)
    hist = compute_risk_history(c, t, bundles)
    traj = classify_trajectory(hist)
    print(traj["trajectory"].value_counts())
    alerts = early_warnings(traj, scored)
    print(f"{len(alerts)} early warnings raised")
    print(alerts[["project_id", "trajectory", "warning_horizon", "warning_type"]].head(10))
