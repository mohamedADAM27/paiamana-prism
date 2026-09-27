"""
Stage 13 (Intervention Priority) + Stage 14 (Systemic Intelligence) of the pipeline.

Priority Attention Index = weighted(risk severity, risk momentum, financial exposure).
Systemic Intelligence adds portfolio-level views: which bottleneck types repeat,
which sectors/ministries concentrate risk (sector fingerprint), and a bottleneck
detector for repeated issues.
"""
import numpy as np
import pandas as pd


def priority_attention_index(scored_df: pd.DataFrame, trajectory_df: pd.DataFrame, state_df: pd.DataFrame) -> pd.DataFrame:
    df = scored_df.merge(trajectory_df, on="project_id", how="left")
    df = df.merge(state_df[["project_id", "original_cost_cr", "ministry", "sector"]], on="project_id", how="left", suffixes=("", "_state"))

    severity = df["composite_risk_score"]
    momentum = (df["risk_velocity"] - df["risk_velocity"].min()) / (df["risk_velocity"].max() - df["risk_velocity"].min() + 1e-9)
    exposure = np.log1p(df["original_cost_cr"]) / np.log1p(df["original_cost_cr"]).max()

    df["risk_severity_norm"] = severity.round(3)
    df["risk_momentum_norm"] = momentum.round(3)
    df["exposure_norm"] = exposure.round(3)
    df["priority_attention_index"] = (0.5 * severity + 0.25 * momentum + 0.25 * exposure).round(3)
    return df.sort_values("priority_attention_index", ascending=False)


def bottleneck_detector(canonical_df: pd.DataFrame) -> pd.DataFrame:
    """Repeated-issue detector: most frequent non-'none' bottleneck categories, overall and by ministry."""
    active = canonical_df[canonical_df["bottleneck_category"] != "none"]
    overall = active["bottleneck_category"].value_counts(normalize=True).mul(100).round(1)
    overall = overall.rename_axis("bottleneck_category").reset_index(name="pct_of_reports")
    by_ministry = (
        active.groupby(["ministry", "bottleneck_category"]).size()
        .groupby(level=0, group_keys=False).apply(lambda s: s / s.sum() * 100)
        .round(1)
    )
    return overall, by_ministry


def sector_fingerprint(state_df: pd.DataFrame) -> pd.DataFrame:
    """Stage 14 [SECTOR FINGERPRINT] -- typical risk pattern per sector."""
    return state_df.groupby("sector").agg(
        n_projects=("project_id", "count"),
        avg_cost_growth_pct=("cost_growth_pct", "mean"),
        avg_slippage_months=("schedule_slippage_months", "mean"),
        avg_completion_gap=("completion_gap_pct", "mean"),
        total_original_cost_cr=("original_cost_cr", "sum"),
    ).round(1).sort_values("avg_cost_growth_pct", ascending=False)


if __name__ == "__main__":
    from canonical import load_canonical
    from data_trust import compute_trust
    from state_engine import compute_state
    from risk_engine import build_training_frame, train_all_risk_models, score_current_projects
    from trajectory import compute_risk_history, classify_trajectory

    c = load_canonical()
    t = compute_trust(c)
    s = compute_state(c)
    bundles = train_all_risk_models(build_training_frame(c, t, cutoff_frac=0.4))
    scored = score_current_projects(c, t, bundles)
    hist = compute_risk_history(c, t, bundles)
    traj = classify_trajectory(hist)

    pai = priority_attention_index(scored, traj, s)
    print(pai[["project_id", "priority_attention_index", "rag_status", "trajectory"]].head(10))
    print(sector_fingerprint(s).head())
