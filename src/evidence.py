"""
Stage 15 of the pipeline: Evidence Intelligence.

Assembles a single structured "evidence package" per project -- project facts,
risk evidence (drivers + contradictions), and forecast evidence -- that feeds both
the Decision Workspace UI and the grounded assistant. Centralising this here means
every downstream consumer sees the same numbers (no drift between dashboard tiles
and assistant answers).
"""
import pandas as pd


def build_evidence_package(project_id: str, *, canonical_df, trust_df, state_df, scored_df,
                            trajectory_df, bundles, analogue_index) -> dict:
    from explainability import global_feature_importance, local_drivers
    from forecasting import forecast_project
    from historical_analogue import find_analogues, analogue_summary
    from risk_engine import build_training_frame

    group = canonical_df[canonical_df["project_id"] == project_id].sort_values("report_month")
    state_row = state_df[state_df["project_id"] == project_id].iloc[0]
    trust_row = trust_df[trust_df["project_id"] == project_id].iloc[0]
    scored_row = scored_df[scored_df["project_id"] == project_id].iloc[0]
    traj_row = trajectory_df[trajectory_df["project_id"] == project_id].iloc[0]

    project_facts = dict(
        project_id=project_id, project_name=group.iloc[-1]["project_name"],
        ministry=state_row["ministry"], sector=state_row["sector"], state=state_row["state"],
        original_cost_cr=state_row["original_cost_cr"], revised_cost_cr=state_row["revised_cost_cr"],
        cost_growth_pct=state_row["cost_growth_pct"], schedule_slippage_months=state_row["schedule_slippage_months"],
        physical_progress_pct=state_row["physical_progress_pct"], completion_gap_pct=state_row["completion_gap_pct"],
        status=state_row["status"], data_confidence_score=trust_row["data_confidence_score"],
    )

    contradictions = {k.replace("flag_", ""): v for k, v in trust_row.items() if k.startswith("flag_") and v}

    all_current = build_training_frame(canonical_df, trust_df, cutoff_frac=1.0)
    proj_current = all_current[all_current["project_id"] == project_id]
    driver_frames = {}
    if not proj_current.empty:
        for risk_name in ("cost", "schedule", "execution"):
            drivers_df = local_drivers(bundles[risk_name], proj_current.iloc[0], all_current, top_n=4)
            driver_frames[risk_name] = drivers_df.to_dict(orient="records")

    forecast = forecast_project(group, horizon_months=6)

    analogues = find_analogues(analogue_index, project_id) if analogue_index else pd.DataFrame()
    analogue_stats = analogue_summary(analogues) if not analogues.empty else {}

    recent_remarks = group["remarks"].dropna().tail(3).tolist()

    return dict(
        project_facts=project_facts,
        risk_evidence=dict(
            cost_risk_score=round(float(scored_row["cost_risk_score"]), 3),
            schedule_risk_score=round(float(scored_row["schedule_risk_score"]), 3),
            execution_risk_score=round(float(scored_row["execution_risk_score"]), 3),
            composite_risk_score=round(float(scored_row["composite_risk_score"]), 3),
            rag_status=scored_row["rag_status"],
            trajectory=traj_row["trajectory"],
            risk_velocity=traj_row["risk_velocity"],
            contradictions=contradictions,
            drivers=driver_frames,
        ),
        forecast_evidence=forecast,
        historical_analogues=analogue_stats,
        recent_remarks=recent_remarks,
    )


if __name__ == "__main__":
    from canonical import load_canonical
    from data_trust import compute_trust
    from state_engine import compute_state
    from risk_engine import build_training_frame, train_all_risk_models, score_current_projects
    from trajectory import compute_risk_history, classify_trajectory
    from historical_analogue import build_analogue_index

    c = load_canonical()
    t = compute_trust(c)
    s = compute_state(c)
    bundles = train_all_risk_models(build_training_frame(c, t, cutoff_frac=0.4))
    scored = score_current_projects(c, t, bundles)
    traj = classify_trajectory(compute_risk_history(c, t, bundles))
    idx = build_analogue_index(s)

    pkg = build_evidence_package(c["project_id"].iloc[0], canonical_df=c, trust_df=t, state_df=s,
                                  scored_df=scored, trajectory_df=traj, bundles=bundles, analogue_index=idx)
    import json
    print(json.dumps(pkg, indent=2, default=str))
