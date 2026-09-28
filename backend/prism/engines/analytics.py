"""Comparative analytics: portfolio trends, group benchmarking, cost-escalation driver analysis.

Covers problem-statement outcomes (e) Benchmarking & Comparative Analytics and
(f) Cost Escalation Driver Analysis.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

GROUPS = {"ministry": "Ministry / Department", "sector": "Sector", "state": "State",
          "implementing_agency": "Implementing agency"}


def portfolio_trends(panel: pd.DataFrame) -> list[dict]:
    """Month-by-month portfolio totals for ongoing projects (what the Flash Report headline shows)."""
    status = panel["status_reported"] if "status_reported" in panel.columns else panel["status"]
    live = panel[status == "Ongoing"]
    g = live.groupby("report_month")
    t = pd.DataFrame({
        "projects": g["project_id"].nunique(),
        "original_cost_cr": g["original_cost_cr"].sum(),
        "revised_cost_cr": g["revised_cost_cr"].sum(),
        "expenditure_cr": g["expenditure"].sum(),
        "delayed": g["slip_months"].apply(lambda s: int((s > 0).sum())),
        "cost_overrun_projects": g["cost_growth_pct"].apply(lambda s: int((s > 0.5).sum())),
        "avg_slip_months": g["slip_months"].mean(),
        "avg_progress": g["progress"].mean(),
        "avg_risk": g["risk_composite"].mean(),
        "reported": g["physical_progress_pct"].apply(lambda s: int(s.notna().sum())),
    })
    t["cost_escalation_pct"] = (t["revised_cost_cr"] / t["original_cost_cr"] - 1) * 100
    t["delayed_pct"] = t["delayed"] / t["projects"] * 100
    # months where most projects did not report (missing report) are shown but flagged
    t["report_missing"] = t["reported"] < 0.5 * t["projects"]
    t = t.reset_index()
    t["report_month"] = t["report_month"].dt.strftime("%Y-%m")
    return t.round(3).to_dict(orient="records")


def benchmark(latest: pd.DataFrame, panel: pd.DataFrame, by: str, min_projects: int = 3) -> dict:
    """Compare groups on outcome, risk and delivery metrics; includes each group's trend."""
    if by not in GROUPS or by not in latest.columns:
        raise KeyError(by)
    live = latest[latest["status"] == "Ongoing"]
    g = live.groupby(by)
    t = pd.DataFrame({
        "ongoing": g.size(),
        "original_cost_cr": g["original_cost_cr"].sum(),
        "revised_cost_cr": g["revised_cost_cr"].sum(),
        "expenditure_cr": g["expenditure"].sum(),
        "median_slip_months": g["slip_months"].median(),
        "delayed_pct": g["slip_months"].apply(lambda s: (s > 0).mean() * 100),
        "cost_overrun_pct_projects": g["cost_growth_pct"].apply(lambda s: (s > 0.5).mean() * 100),
        "avg_progress": g["progress"].mean(),
        "avg_gap_vs_plan": g["completion_gap"].mean(),
        "avg_risk": g["risk_composite"].mean(),
        "red": g["rag"].apply(lambda s: int((s == "Red").sum())),
        "deteriorating": g["trajectory"].apply(lambda s: int(s.isin(["Deteriorating", "Rapidly Deteriorating"]).sum())),
        "avg_data_confidence": g["data_confidence"].mean(),
    })
    done = latest[latest["status"] == "Completed"].groupby(by)
    t["completed"] = done.size()
    t["completed_final_cost_growth"] = done["cost_growth_pct"].median()
    t["completed_final_slip"] = done["slip_months"].median()
    t["cost_escalation_pct"] = (t["revised_cost_cr"] / t["original_cost_cr"] - 1) * 100
    t["spend_pct"] = t["expenditure_cr"] / t["revised_cost_cr"] * 100
    t = t[t["ongoing"] >= min_projects].sort_values("revised_cost_cr", ascending=False)
    # portfolio reference values so every group can be read against the whole
    ref = {"delayed_pct": (live["slip_months"] > 0).mean() * 100,
           "cost_escalation_pct": (live["revised_cost_cr"].sum() / live["original_cost_cr"].sum() - 1) * 100,
           "median_slip_months": live["slip_months"].median(), "avg_risk": live["risk_composite"].mean(),
           "avg_progress": live["progress"].mean()}
    trend = (panel[(panel["status"] == "Ongoing") & panel[by].isin(t.index[:8])]
             .groupby([by, "report_month"]).agg(rev=("revised_cost_cr", "sum"), orig=("original_cost_cr", "sum"),
                                                slip=("slip_months", "median")).reset_index())
    trend["cost_escalation_pct"] = (trend["rev"] / trend["orig"] - 1) * 100
    trend["report_month"] = trend["report_month"].dt.strftime("%Y-%m")
    return {
        "by": by, "label": GROUPS[by], "reference": {k: round(float(v), 2) for k, v in ref.items()},
        "rows": [{"name": str(i), **{k: (None if pd.isna(v) else round(float(v), 2)) for k, v in r.items()}}
                 for i, r in t.iterrows()],
        "trend": trend[[by, "report_month", "cost_escalation_pct", "slip"]].rename(columns={by: "name"})
        .round(2).to_dict(orient="records"),
    }


def cost_drivers(latest: pd.DataFrame, global_shap: dict) -> dict:
    """Where does cost escalation come from, and what is it associated with?"""
    live = latest[latest["status"] == "Ongoing"].copy()
    live["overrun_cr"] = (live["revised_cost_cr"] - live["original_cost_cr"]).clip(lower=0)
    raw_total = float(live["overrun_cr"].sum())
    total = raw_total or 1.0

    def share(col):
        s = live.groupby(col)["overrun_cr"].sum().sort_values(ascending=False)
        return [{"name": str(k), "overrun_cr": round(float(v), 1), "share_pct": round(float(v / total * 100), 2),
                 "projects": int((live[col] == k).sum())} for k, v in s.head(12).items()]

    top = live.sort_values("overrun_cr", ascending=False)
    top["cum_share"] = top["overrun_cr"].cumsum() / total * 100
    n80 = int((top["cum_share"] < 80).sum() + 1)
    pareto = [{"project_id": r.project_id, "project_name": r.project_name, "ministry": r.ministry,
               "original_cost_cr": round(float(r.original_cost_cr), 1), "revised_cost_cr": round(float(r.revised_cost_cr), 1),
               "overrun_cr": round(float(r.overrun_cr), 1), "cost_growth_pct": round(float(r.cost_growth_pct), 1),
               "slip_months": int(r.slip_months), "cum_share": round(float(r.cum_share), 1)}
              for r in top.head(20).itertuples()]

    # time-cost link: does delay go with cost escalation?
    bins = pd.cut(live["slip_months"], [-1, 0, 12, 24, 48, 1e9], labels=["On time", "1-12 m", "13-24 m", "25-48 m", ">48 m"])
    link = live.groupby(bins, observed=False).agg(projects=("project_id", "size"),
                                                  mean_cost_growth=("cost_growth_pct", "mean"),
                                                  median_cost_growth=("cost_growth_pct", "median"),
                                                  share_with_overrun=("cost_growth_pct", lambda s: (s > 0.5).mean() * 100))
    link = [{"delay_band": str(k), **{c: (None if pd.isna(v) else round(float(v), 2)) for c, v in r.items()}}
            for k, r in link.iterrows()]

    # interpretable regression (statsmodels OLS with robust errors): cost growth ~ project characteristics
    reg = None
    d = live[["cost_growth_pct", "slip_months", "log_original_cost", "elapsed_frac", "progress", "sector"]].dropna()
    d = d[d["cost_growth_pct"].between(-50, 500)]
    if len(d) > 60 and d["cost_growth_pct"].std() > 1e-6:
        top_sectors = d["sector"].value_counts().index[:8]
        d["sector_grp"] = np.where(d["sector"].isin(top_sectors), d["sector"], "Other")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            m = smf.ols("cost_growth_pct ~ slip_months + log_original_cost + elapsed_frac + progress + C(sector_grp)",
                        data=d).fit(cov_type="HC3")
        labels = {"slip_months": "Schedule slippage (per month)", "log_original_cost": "Project size (x10 sanctioned cost)",
                  "elapsed_frac": "Share of original schedule elapsed", "progress": "Physical progress (per pp)"}
        coefs = []
        for name, coef in m.params.items():
            if name == "Intercept":
                continue
            label = labels.get(name, name.replace("C(sector_grp)[T.", "Sector: ").rstrip("]"))
            ci = m.conf_int().loc[name]
            coefs.append({"term": label, "coef": round(float(coef), 3), "ci_low": round(float(ci[0]), 3),
                          "ci_high": round(float(ci[1]), 3), "p_value": round(float(m.pvalues[name]), 4),
                          "significant": bool(m.pvalues[name] < 0.05)})
        reg = {"n": int(m.nobs), "r2": round(float(m.rsquared), 3), "coefficients": coefs,
               "baseline_sector": sorted(set(d["sector_grp"]) - {c["term"].replace("Sector: ", "") for c in coefs})[:1],
               "note": "Association, not causation: coefficients are % points of cost growth per unit, "
                       "controlling for the other terms (heteroskedasticity-robust HC3 errors)."}
    return {
        "total_overrun_cr": round(raw_total, 1), "projects_with_overrun": int((live["overrun_cr"] > 0).sum()),
        "projects_for_80pct": n80 if raw_total > 0 else None, "by_ministry": share("ministry"), "by_sector": share("sector"),
        "by_state": share("state"), "pareto": pareto, "time_cost_link": link, "regression": reg,
        "model_drivers": global_shap.get("cost_12", [])[:12],
    }
