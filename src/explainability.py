"""
Stage 9 of the pipeline: Explainability Engine.

SHAP itself isn't installed in this environment (no wheel yet for this Python
version), so this implements an occlusion-based marginal-contribution attribution
that approximates SHAP's intuition: for each feature, replace it with the
population median and measure how much the model's predicted risk moves. This is
a drop-in-compatible interface -- swapping in `shap.TreeExplainer` later is a
one-function change (see `local_drivers`).
"""
import numpy as np
import pandas as pd

from risk_engine import FEATURE_COLS

FEATURE_LABELS = {
    "elapsed_frac": "Schedule elapsed (% of planned duration used)",
    "cost_growth_so_far_pct": "Cost growth reported so far",
    "revision_count_so_far": "Cost revision already sanctioned",
    "expenditure_ratio_pct": "Expenditure vs sanctioned cost ratio",
    "progress_pct": "Physical progress achieved",
    "progress_velocity": "Recent progress velocity (%/month)",
    "completion_gap_so_far": "Gap vs expected linear progress",
    "original_cost_cr": "Project size (original cost)",
    "n_bottleneck_reports": "Number of bottleneck narratives reported",
    "data_confidence_score": "Underlying data confidence score",
    "contractor_credit_score": "Contractor credit health (non-CUF)",
    "land_acquisition_friction_score": "Land acquisition friction (non-CUF)",
    "weather_geopolitical_risk_index": "Weather/geopolitical risk (non-CUF)",
}


def global_feature_importance(bundle) -> pd.DataFrame:
    importances = bundle.ml_model.feature_importances_
    df = pd.DataFrame({
        "feature": bundle.feature_cols,
        "label": [FEATURE_LABELS.get(f, f) for f in bundle.feature_cols],
        "importance": importances,
    }).sort_values("importance", ascending=False)
    df["importance_pct"] = (df["importance"] / df["importance"].sum() * 100).round(1)
    return df.reset_index(drop=True)


def local_drivers(bundle, row: pd.Series, background_df: pd.DataFrame, top_n: int = 5) -> pd.DataFrame:
    """Occlusion-based local attribution for a single project's prediction."""
    feature_cols = bundle.feature_cols
    x = row[feature_cols].fillna(0.0).to_frame().T.astype(float)
    base_pred = float(bundle.ml_model.predict_proba(x)[:, 1][0])

    medians = background_df[feature_cols].median()
    contributions = []
    for f in feature_cols:
        x_ablated = x.copy()
        x_ablated[f] = medians[f]
        ablated_pred = float(bundle.ml_model.predict_proba(x_ablated)[:, 1][0])
        contributions.append(base_pred - ablated_pred)  # positive = feature pushes risk UP

    df = pd.DataFrame({
        "feature": feature_cols,
        "label": [FEATURE_LABELS.get(f, f) for f in feature_cols],
        "value": x.iloc[0].values,
        "contribution": contributions,
    })
    df["direction"] = np.where(df["contribution"] >= 0, "increases risk", "decreases risk")
    df = df.reindex(df["contribution"].abs().sort_values(ascending=False).index).head(top_n)
    df["base_prediction"] = round(base_pred, 3)
    return df.reset_index(drop=True)


if __name__ == "__main__":
    from canonical import load_canonical
    from data_trust import compute_trust
    from risk_engine import build_training_frame, train_all_risk_models

    c = load_canonical()
    t = compute_trust(c)
    train_df = build_training_frame(c, t, cutoff_frac=1.0)
    bundles = train_all_risk_models(build_training_frame(c, t, cutoff_frac=0.4))

    print(global_feature_importance(bundles["cost"]))
    sample_row = train_df.iloc[0]
    print(f"\nLocal drivers for {sample_row['project_id']}:")
    print(local_drivers(bundles["cost"], sample_row, train_df))
