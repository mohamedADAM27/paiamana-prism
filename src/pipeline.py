"""
Orchestrates the full PAIMANA/OCMS prototype pipeline end-to-end (stages 1-17),
producing a single bundle of dataframes/models consumed by app.py. Kept separate
from app.py so it can also be run standalone / from a notebook / tested in CI.
"""
from canonical import load_canonical
from data_trust import compute_trust
from state_engine import compute_state
from risk_engine import build_training_frame, train_all_risk_models, score_current_projects, cuf_gap_analysis
from trajectory import compute_risk_history, classify_trajectory, early_warnings
from historical_analogue import build_analogue_index
from intervention import priority_attention_index, bottleneck_detector, sector_fingerprint


def run_pipeline() -> dict:
    canonical_df = load_canonical()
    trust_df = compute_trust(canonical_df)
    state_df = compute_state(canonical_df)

    training_df = build_training_frame(canonical_df, trust_df, cutoff_frac=0.4)
    bundles = train_all_risk_models(training_df)
    benchmark_metrics = {k: b.metrics for k, b in bundles.items()}

    scored_df = score_current_projects(canonical_df, trust_df, bundles)
    risk_history = compute_risk_history(canonical_df, trust_df, bundles)
    trajectory_df = classify_trajectory(risk_history)
    alerts_df = early_warnings(trajectory_df, scored_df)

    pai_df = priority_attention_index(scored_df, trajectory_df, state_df)
    bottleneck_overall, bottleneck_by_ministry = bottleneck_detector(canonical_df)
    sector_fp_df = sector_fingerprint(state_df)

    analogue_index = build_analogue_index(state_df)
    cuf_gap_df = cuf_gap_analysis(canonical_df, trust_df, cutoff_frac=0.2)

    return dict(
        canonical_df=canonical_df, trust_df=trust_df, state_df=state_df,
        bundles=bundles, benchmark_metrics=benchmark_metrics,
        scored_df=scored_df, trajectory_df=trajectory_df, alerts_df=alerts_df,
        pai_df=pai_df, bottleneck_overall=bottleneck_overall, bottleneck_by_ministry=bottleneck_by_ministry,
        sector_fp_df=sector_fp_df, analogue_index=analogue_index, cuf_gap_df=cuf_gap_df,
    )


if __name__ == "__main__":
    bundle = run_pipeline()
    print("Pipeline OK. Keys:", list(bundle.keys()))
    print(f"{len(bundle['canonical_df'])} snapshot rows, {len(bundle['scored_df'])} scored projects, "
          f"{len(bundle['alerts_df'])} early warnings")
