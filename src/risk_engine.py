"""
Stage 6 (Risk Engine) + Stage 11 (Model Benchmark) of the pipeline.

Trains ML models to predict:
  R1 Cost Risk      -- probability a project's final cost growth will exceed 25%
  R2 Schedule Risk   -- probability a project's schedule slippage will exceed 12 months
  R3 Implementation Risk -- probability of poor execution (completion_gap > 10 pts)

Because the synthetic panel already reveals each project's *final* outcome (it is a
completed simulation), we build training examples from *early-life snapshots*
(first 40% of a project's reported history) to predict the *eventual* outcome --
this mirrors the real early-warning use case: predict overrun before it fully
materializes, using only information available at that point in time.

Also implements Stage 11 Model Benchmark: trains a simple logistic-regression /
linear baseline alongside the gradient-boosting model and reports AUC / accuracy
for both, directly addressing the "AI/ML vs conventional statistical" requirement.
"""
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import roc_auc_score, accuracy_score
from sklearn.preprocessing import StandardScaler

CUF_FEATURE_COLS = [
    "elapsed_frac", "cost_growth_so_far_pct", "revision_count_so_far",
    "expenditure_ratio_pct", "progress_pct", "progress_velocity", "completion_gap_so_far",
    "original_cost_cr", "n_bottleneck_reports", "data_confidence_score",
]
NON_CUF_FEATURE_COLS = [
    "contractor_credit_score", "land_acquisition_friction_score", "weather_geopolitical_risk_index",
]
FEATURE_COLS = CUF_FEATURE_COLS  # default (CUF-only) feature set used by the production bundles

COST_RISK_THRESHOLD = 25.0     # final cost growth % considered "high risk"
SCHEDULE_RISK_THRESHOLD = 12   # final slippage months considered "high risk"
EXECUTION_RISK_THRESHOLD = 10.0  # final completion gap pts considered "high risk"


def build_training_frame(canonical_df: pd.DataFrame, trust_df: pd.DataFrame, cutoff_frac: float = 0.4) -> pd.DataFrame:
    trust_lookup = trust_df.set_index("project_id")["data_confidence_score"].to_dict()
    rows = []
    for pid, group in canonical_df.groupby("project_id"):
        group = group.sort_values("report_month").reset_index(drop=True)
        n = len(group)
        if n < 5:
            continue
        cutoff = max(int(n * cutoff_frac), 3)
        early = group.iloc[:cutoff]
        final = group.iloc[-1]

        original_cost = final["original_cost_cr"]
        final_cost_growth = (final["revised_cost_cr"] - original_cost) / original_cost * 100 if original_cost else 0.0
        final_slippage = (final["revised_completion"].year - final["target_completion"].year) * 12 + \
                          (final["revised_completion"].month - final["target_completion"].month)

        start = final["start_date"]
        elapsed_final = max((final["report_month"].year - start.year) * 12 + (final["report_month"].month - start.month), 1)
        planned = max((final["target_completion"].year - start.year) * 12 + (final["target_completion"].month - start.month), 1)
        expected_final = min(100.0, 100.0 * elapsed_final / planned)
        final_progress = early["physical_progress_pct"].ffill().iloc[-1] if early["physical_progress_pct"].notna().any() else group["physical_progress_pct"].ffill().iloc[cutoff - 1]
        actual_final_progress = group["physical_progress_pct"].ffill().iloc[-1]
        final_completion_gap = expected_final - actual_final_progress

        early_last = early.iloc[-1]
        early_cost = early_last["revised_cost_cr"] if pd.notna(early_last["revised_cost_cr"]) else original_cost
        cost_growth_so_far = (early_cost - original_cost) / original_cost * 100 if original_cost else 0.0
        elapsed_so_far = max((early_last["report_month"].year - start.year) * 12 + (early_last["report_month"].month - start.month), 1)
        expected_so_far = min(100.0, 100.0 * elapsed_so_far / planned)
        progress_ffill = early["physical_progress_pct"].ffill()
        progress_so_far = float(progress_ffill.iloc[-1]) if progress_ffill.notna().any() else 0.0
        completion_gap_so_far = expected_so_far - progress_so_far

        recent = progress_ffill.tail(4)
        velocity = float((recent.iloc[-1] - recent.iloc[0]) / max(len(recent) - 1, 1)) if len(recent) >= 2 else 0.0

        exp_ratio = (early["cumulative_expenditure_cr"].ffill().iloc[-1] / early_cost * 100) if early["cumulative_expenditure_cr"].notna().any() and early_cost else np.nan
        n_bottleneck = int((early["bottleneck_category"] != "none").sum())

        rows.append(dict(
            project_id=pid,
            elapsed_frac=round(elapsed_so_far / planned, 3),
            cost_growth_so_far_pct=round(cost_growth_so_far, 2),
            revision_count_so_far=int((early["revised_cost_cr"] > original_cost * 1.01).any()),
            expenditure_ratio_pct=round(exp_ratio, 2) if pd.notna(exp_ratio) else 0.0,
            progress_pct=round(progress_so_far, 2),
            progress_velocity=round(velocity, 3),
            completion_gap_so_far=round(completion_gap_so_far, 2),
            original_cost_cr=original_cost,
            n_bottleneck_reports=n_bottleneck,
            data_confidence_score=trust_lookup.get(pid, 90.0),
            contractor_credit_score=final.get("contractor_credit_score", np.nan),
            land_acquisition_friction_score=final.get("land_acquisition_friction_score", np.nan),
            weather_geopolitical_risk_index=final.get("weather_geopolitical_risk_index", np.nan),
            final_cost_growth_pct=round(final_cost_growth, 2),
            final_slippage_months=int(final_slippage),
            final_completion_gap=round(final_completion_gap, 2),
            label_cost_risk=int(final_cost_growth > COST_RISK_THRESHOLD),
            label_schedule_risk=int(final_slippage > SCHEDULE_RISK_THRESHOLD),
            label_execution_risk=int(final_completion_gap > EXECUTION_RISK_THRESHOLD),
        ))
    return pd.DataFrame(rows)


class RiskModelBundle:
    """Holds trained ML + baseline statistical model for one risk dimension, plus benchmark metrics."""

    def __init__(self, name, label_col, feature_cols=None):
        self.name = name
        self.label_col = label_col
        self.feature_cols = feature_cols or FEATURE_COLS
        self.scaler = StandardScaler()
        self.ml_model = GradientBoostingClassifier(random_state=42, n_estimators=150, max_depth=3, learning_rate=0.08)
        self.baseline_model = LogisticRegression(max_iter=1000)
        self.metrics = {}

    def fit(self, df: pd.DataFrame):
        X = df[self.feature_cols].fillna(0.0)
        y = df[self.label_col]
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.25, random_state=42, stratify=y if y.nunique() > 1 else None)

        Xs_train = self.scaler.fit_transform(X_train)
        Xs_test = self.scaler.transform(X_test)

        self.ml_model.fit(X_train, y_train)
        self.baseline_model.fit(Xs_train, y_train)

        def safe_auc(y_true, scores):
            return roc_auc_score(y_true, scores) if y_true.nunique() > 1 else float("nan")

        ml_proba = self.ml_model.predict_proba(X_test)[:, 1]
        base_proba = self.baseline_model.predict_proba(Xs_test)[:, 1]

        self.metrics = {
            "risk": self.name,
            "n_train": len(X_train), "n_test": len(X_test),
            "ml_auc": round(safe_auc(y_test, ml_proba), 3),
            "ml_accuracy": round(accuracy_score(y_test, self.ml_model.predict(X_test)), 3),
            "baseline_auc": round(safe_auc(y_test, base_proba), 3),
            "baseline_accuracy": round(accuracy_score(y_test, self.baseline_model.predict(Xs_test)), 3),
            "positive_rate": round(float(y.mean()), 3),
        }
        # refit on full data for production scoring
        self.scaler.fit(X)
        self.ml_model.fit(X, y)
        self.baseline_model.fit(self.scaler.transform(X), y)
        return self

    def predict_proba(self, df: pd.DataFrame) -> np.ndarray:
        X = df[self.feature_cols].fillna(0.0)
        return self.ml_model.predict_proba(X)[:, 1]


def train_all_risk_models(training_df: pd.DataFrame) -> dict:
    bundles = {
        "cost": RiskModelBundle("cost_risk", "label_cost_risk").fit(training_df),
        "schedule": RiskModelBundle("schedule_risk", "label_schedule_risk").fit(training_df),
        "execution": RiskModelBundle("execution_risk", "label_execution_risk").fit(training_df),
    }
    return bundles


def score_current_projects(canonical_df: pd.DataFrame, trust_df: pd.DataFrame, bundles: dict) -> pd.DataFrame:
    """Score every project using its FULL history to date (cutoff_frac=1.0) -- i.e. present-day risk."""
    current_frame = build_training_frame(canonical_df, trust_df, cutoff_frac=1.0)
    current_frame["cost_risk_score"] = bundles["cost"].predict_proba(current_frame)
    current_frame["schedule_risk_score"] = bundles["schedule"].predict_proba(current_frame)
    current_frame["execution_risk_score"] = bundles["execution"].predict_proba(current_frame)
    current_frame["composite_risk_score"] = current_frame[
        ["cost_risk_score", "schedule_risk_score", "execution_risk_score"]
    ].mean(axis=1)

    def rag(score):
        if score >= 0.6:
            return "Red"
        if score >= 0.35:
            return "Amber"
        return "Green"

    current_frame["rag_status"] = current_frame["composite_risk_score"].apply(rag)
    return current_frame


def cuf_gap_analysis(canonical_df: pd.DataFrame, trust_df: pd.DataFrame, cutoff_frac: float = 0.2) -> pd.DataFrame:
    """Stage 14 [CUF SUFFICIENCY] -- quantify incremental predictive value of
    supplementary non-CUF variables (ps.md section 4.3) over CUF-only fields, for
    each risk dimension. Uses an *early* cutoff (default 20% of project life) since
    that is precisely where CUF progress/expenditure fields carry the least signal
    and non-CUF variables (contractor credit risk, land-acquisition friction,
    weather/geopolitical risk) matter most for early warning."""
    early_df = build_training_frame(canonical_df, trust_df, cutoff_frac=cutoff_frac)
    label_map = {"cost": "label_cost_risk", "schedule": "label_schedule_risk", "execution": "label_execution_risk"}
    rows = []
    for risk_name, label_col in label_map.items():
        cuf_only = RiskModelBundle(f"{risk_name}_cuf_only", label_col, feature_cols=CUF_FEATURE_COLS).fit(early_df)
        enhanced = RiskModelBundle(f"{risk_name}_enhanced", label_col,
                                    feature_cols=CUF_FEATURE_COLS + NON_CUF_FEATURE_COLS).fit(early_df)
        rows.append(dict(
            risk_dimension=risk_name,
            cuf_only_auc=cuf_only.metrics["ml_auc"],
            cuf_plus_noncuf_auc=enhanced.metrics["ml_auc"],
            auc_uplift=round(enhanced.metrics["ml_auc"] - cuf_only.metrics["ml_auc"], 3),
        ))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    from canonical import load_canonical
    from data_trust import compute_trust

    c = load_canonical()
    t = compute_trust(c)
    train_df = build_training_frame(c, t, cutoff_frac=0.4)
    print("Training rows:", len(train_df))
    bundles = train_all_risk_models(train_df)
    for b in bundles.values():
        print(b.metrics)
    scored = score_current_projects(c, t, bundles)
    print(scored["rag_status"].value_counts())
    print(cuf_gap_analysis(c, t))
