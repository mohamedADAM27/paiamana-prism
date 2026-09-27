"""
PAIMANA/OCMS AI-Powered Infrastructure Project Monitoring -- Prototype Dashboard.

Run with: streamlit run app.py
"""
import os
import sys
from datetime import datetime

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from pipeline import run_pipeline
from evidence import build_evidence_package
from assistant import answer_question, project_brief, decision_brief, system_brief
from scenario import compare_scenarios
from historical_analogue import find_analogues

st.set_page_config(page_title="PAIMANA AI Monitoring", layout="wide", page_icon="📊")

DECISIONS_LOG = os.path.join("data", "processed", "decisions_log.csv")

RAG_COLORS = {"Red": "#d62728", "Amber": "#e6a817", "Green": "#2ca02c"}


@st.cache_resource(show_spinner="Running data pipeline (ingestion -> trust -> risk -> forecasting)...")
def get_pipeline_bundle():
    return run_pipeline()


def load_decisions_log() -> pd.DataFrame:
    cols = ["timestamp", "project_id", "decision", "reasoning", "evidence_used", "assigned_action", "authority"]
    if os.path.exists(DECISIONS_LOG):
        return pd.read_csv(DECISIONS_LOG)
    return pd.DataFrame(columns=cols)


def append_decision(row: dict):
    os.makedirs(os.path.dirname(DECISIONS_LOG), exist_ok=True)
    df = load_decisions_log()
    df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
    df.to_csv(DECISIONS_LOG, index=False)


bundle = get_pipeline_bundle()
scored_df = bundle["scored_df"]
state_df = bundle["state_df"]
trust_df = bundle["trust_df"]
trajectory_df = bundle["trajectory_df"]
alerts_df = bundle["alerts_df"]
pai_df = bundle["pai_df"]
canonical_df = bundle["canonical_df"]
sector_fp_df = bundle["sector_fp_df"]
bottleneck_overall = bundle["bottleneck_overall"]
bottleneck_by_ministry = bundle["bottleneck_by_ministry"]
cuf_gap_df = bundle["cuf_gap_df"]
benchmark_metrics = bundle["benchmark_metrics"]
bundles = bundle["bundles"]
analogue_index = bundle["analogue_index"]

portfolio = scored_df.merge(state_df, on="project_id", suffixes=("", "_st"))

st.title("📊 PAIMANA -- AI-Powered Infrastructure Project Monitoring (Prototype)")
st.caption(
    "SIH Problem Statement 26103 · MoSPI/IPMD · Synthetic data mirrors PAIMANA/OCMS CUF fields "
    "(no public bulk dataset exists for the real portal) -- see README for methodology and caveats."
)

tabs = st.tabs([
    "🏠 Portfolio Overview", "🔍 Project Explorer", "🚨 Early Warnings",
    "📈 Model Benchmark & CUF Gap", "🧭 Systemic Intelligence", "🗂️ Decision Workspace",
])

# ---------------------------------------------------------------- Portfolio Overview
with tabs[0]:
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Monitored Projects", f"{len(portfolio):,}")
    c2.metric("Original Cost (Cr)", f"₹{portfolio['original_cost_cr'].sum():,.0f}")
    c3.metric("Revised Cost (Cr)", f"₹{portfolio['revised_cost_cr'].sum():,.0f}",
              delta=f"+{(portfolio['revised_cost_cr'].sum() - portfolio['original_cost_cr'].sum()):,.0f} Cr overrun")
    c4.metric("Red-flagged Projects", int((portfolio["rag_status"] == "Red").sum()))
    c5.metric("Avg Data Confidence", f"{trust_df['data_confidence_score'].mean():.1f}/100")

    col_a, col_b = st.columns([1, 1])
    with col_a:
        rag_counts = portfolio["rag_status"].value_counts().reindex(["Red", "Amber", "Green"]).fillna(0)
        fig = px.pie(values=rag_counts.values, names=rag_counts.index, hole=0.55,
                     color=rag_counts.index, color_discrete_map=RAG_COLORS, title="Portfolio Risk Status (RAG)")
        st.plotly_chart(fig, use_container_width=True)
    with col_b:
        by_ministry = portfolio.groupby("ministry")["composite_risk_score"].mean().sort_values(ascending=True)
        fig = px.bar(by_ministry, orientation="h", title="Average Composite Risk Score by Ministry",
                     labels={"value": "Avg Risk Score", "ministry": ""})
        fig.update_layout(showlegend=False)
        st.plotly_chart(fig, use_container_width=True)

    st.subheader("Risk Heatmap: Sector x Ministry")
    heat = portfolio.groupby(["ministry", "sector"])["composite_risk_score"].mean().reset_index()
    if not heat.empty:
        pivot = heat.pivot(index="sector", columns="ministry", values="composite_risk_score")
        fig = px.imshow(pivot, aspect="auto", color_continuous_scale="RdYlGn_r",
                         labels=dict(color="Avg Risk"))
        st.plotly_chart(fig, use_container_width=True)

    st.subheader("Portfolio Table")
    display_cols = ["project_id", "ministry", "sector", "original_cost_cr", "cost_growth_pct",
                     "schedule_slippage_months", "physical_progress_pct", "composite_risk_score", "rag_status"]
    st.dataframe(portfolio[display_cols].sort_values("composite_risk_score", ascending=False),
                 use_container_width=True, height=350)

# ---------------------------------------------------------------- Project Explorer
with tabs[1]:
    project_ids = sorted(portfolio["project_id"].unique())
    pid = st.selectbox("Select a project", project_ids)

    pkg = build_evidence_package(pid, canonical_df=canonical_df, trust_df=trust_df, state_df=state_df,
                                  scored_df=scored_df, trajectory_df=trajectory_df, bundles=bundles,
                                  analogue_index=analogue_index)
    facts = pkg["project_facts"]
    risk = pkg["risk_evidence"]

    st.subheader(f"{facts['project_name']}  ·  {facts['project_id']}")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Cost Growth", f"{facts['cost_growth_pct']:.1f}%")
    m2.metric("Schedule Slippage", f"{facts['schedule_slippage_months']} mo")
    m3.metric("Physical Progress", f"{facts['physical_progress_pct']:.1f}%")
    m4.metric("Composite Risk", f"{risk['composite_risk_score']:.2f}", risk["rag_status"])

    grp = canonical_df[canonical_df["project_id"] == pid].sort_values("report_month")
    col1, col2 = st.columns(2)
    with col1:
        fig = px.line(grp, x="report_month", y="physical_progress_pct", markers=True,
                       title="Physical Progress Over Time")
        st.plotly_chart(fig, use_container_width=True)
    with col2:
        fig = px.line(grp, x="report_month", y="cumulative_expenditure_cr", markers=True,
                       title="Cumulative Expenditure Over Time")
        fig.add_hline(y=facts["revised_cost_cr"], line_dash="dash", annotation_text="Revised Sanctioned Cost")
        st.plotly_chart(fig, use_container_width=True)

    st.markdown("#### Risk Drivers (occlusion-based local attribution)")
    dcols = st.columns(3)
    for dcol, dim in zip(dcols, ("cost", "schedule", "execution")):
        with dcol:
            st.caption(f"{dim.title()} Risk = {risk[f'{dim}_risk_score']:.2f}")
            drivers = risk["drivers"].get(dim, [])
            if drivers:
                ddf = pd.DataFrame(drivers)[["label", "contribution", "direction"]]
                st.dataframe(ddf, hide_index=True, use_container_width=True)

    st.markdown("#### Forecast (next 6 months, trend-based)")
    fc = pkg["forecast_evidence"]
    months_future = [f"M+{i+1}" for i in range(fc["horizon_months"])]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=months_future, y=fc["progress_forecast"], name="Progress forecast (%)"))
    upper = [p + c for p, c in zip(fc["progress_forecast"], fc["progress_ci"])]
    lower = [max(0, p - c) for p, c in zip(fc["progress_forecast"], fc["progress_ci"])]
    fig.add_trace(go.Scatter(x=months_future + months_future[::-1], y=upper + lower[::-1],
                              fill="toself", fillcolor="rgba(0,100,255,0.1)", line=dict(width=0), name="Confidence band"))
    st.plotly_chart(fig, use_container_width=True)
    if fc["estimated_months_to_completion"]:
        st.info(f"At current velocity ({fc['velocity_pct_per_month']}%/month), estimated **"
                f"{fc['estimated_months_to_completion']} months** to reach 100% completion.")

    st.markdown("#### Historical Analogues")
    analogues = find_analogues(analogue_index, pid)
    if not analogues.empty:
        st.dataframe(analogues, hide_index=True, use_container_width=True)
    else:
        st.caption("No comparable analogues found.")

    st.markdown("#### Scenario Analysis")
    st.caption(compare_scenarios(grp).attrs["disclaimer"])
    st.dataframe(compare_scenarios(grp), hide_index=True, use_container_width=True)

    st.markdown("#### 🤖 Project Intelligence Assistant (grounded, template-based)")
    q = st.selectbox("Ask a question", [
        "What happened?", "What's next?", "Is this recurring?", "Where is the bottleneck?",
    ], key=f"q_{pid}")
    sector_row = sector_fp_df.loc[facts["sector"]] if facts["sector"] in sector_fp_df.index else None
    if "recurring" in q.lower() or "bottleneck" in q.lower():
        ans = system_brief(pkg, sector_fingerprint_row=sector_row, bottleneck_row=bottleneck_overall)
    else:
        ans = answer_question(q, pkg)
    st.markdown(ans)

# ---------------------------------------------------------------- Early Warnings
with tabs[2]:
    st.subheader(f"🚨 {len(alerts_df)} Active Early Warnings")
    st.caption("Projects flagged as Deteriorating / Rapidly Deteriorating with an estimated warning horizon.")
    if alerts_df.empty:
        st.success("No active early warnings.")
    else:
        show = alerts_df.merge(state_df[["project_id", "ministry", "sector", "original_cost_cr"]], on="project_id")
        show = show[["project_id", "ministry", "sector", "original_cost_cr", "trajectory",
                     "warning_horizon", "warning_type", "composite_risk_score", "rag_status"]]
        st.dataframe(show, hide_index=True, use_container_width=True, height=500)

# ---------------------------------------------------------------- Model Benchmark
with tabs[3]:
    st.subheader("AI/ML vs Conventional Statistical Benchmark")
    st.caption("ps.md dimension 2: benchmarking gradient-boosting (ML) against logistic regression (baseline statistical) "
               "for each risk dimension, on held-out test data.")
    bench_rows = []
    for name, m in benchmark_metrics.items():
        bench_rows.append(dict(risk_dimension=name, ml_model="Gradient Boosting", ml_auc=m["ml_auc"],
                                ml_accuracy=m["ml_accuracy"], baseline_model="Logistic Regression",
                                baseline_auc=m["baseline_auc"], baseline_accuracy=m["baseline_accuracy"],
                                n_test=m["n_test"]))
    bench_df = pd.DataFrame(bench_rows)
    bench_df["ml_uplift_auc"] = (bench_df["ml_auc"] - bench_df["baseline_auc"]).round(3)
    st.dataframe(bench_df, hide_index=True, use_container_width=True)
    fig = px.bar(bench_df.melt(id_vars="risk_dimension", value_vars=["ml_auc", "baseline_auc"]),
                 x="risk_dimension", y="value", color="variable", barmode="group",
                 title="ROC-AUC: ML vs Statistical Baseline")
    st.plotly_chart(fig, use_container_width=True)
    st.caption("Note: high AUCs reflect clean synthetic archetypes; real PAIMANA data will be noisier -- "
               "the important artifact is the benchmarking *mechanism*, reproducible on real data.")

    st.subheader("CUF Field Utility & Non-CUF Variable Gap Analysis")
    st.caption("ps.md dimension 3: does adding non-CUF variables (contractor credit risk, land-acquisition "
               "friction, weather/geopolitical risk index) improve early-warning accuracy over CUF-only fields? "
               "Evaluated at an early cutoff (20% of project life) where the value of extra signal matters most.")
    st.dataframe(cuf_gap_df, hide_index=True, use_container_width=True)
    max_uplift = cuf_gap_df["auc_uplift"].max()
    if max_uplift > 0.02:
        st.success(f"Non-CUF variables show a measurable uplift (up to +{max_uplift:.3f} AUC) -- "
                    "worth prioritising for CUF form extension.")
    else:
        st.warning("At current sample size, non-CUF variable uplift is within noise -- inconclusive. "
                    "Recommend validating on a larger real dataset before extending the CUF form.")

# ---------------------------------------------------------------- Systemic Intelligence
with tabs[4]:
    st.subheader("Bottleneck Detector (repeated issues, portfolio-wide)")
    fig = px.bar(bottleneck_overall.sort_values("pct_of_reports"), x="pct_of_reports", y="bottleneck_category",
                 orientation="h", title="% of Flagged Progress Reports by Bottleneck Category")
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Sector Fingerprint")
    st.caption("Typical cost/schedule risk pattern per sector -- for cross-sector benchmarking.")
    st.dataframe(sector_fp_df, use_container_width=True)

    st.subheader("Priority Attention Index")
    st.caption("Combines risk severity (50%), risk momentum/trend (25%) and financial exposure (25%) "
               "to rank where administrative attention is most urgently needed.")
    top_pai = pai_df[["project_id", "ministry", "sector", "priority_attention_index", "rag_status",
                       "trajectory", "original_cost_cr"]].head(25)
    st.dataframe(top_pai, hide_index=True, use_container_width=True, height=400)

# ---------------------------------------------------------------- Decision Workspace
with tabs[5]:
    st.subheader("🗂️ Decision Workspace")
    project_ids2 = sorted(portfolio["project_id"].unique())
    pid2 = st.selectbox("Project", project_ids2, key="decision_pid")

    pkg2 = build_evidence_package(pid2, canonical_df=canonical_df, trust_df=trust_df, state_df=state_df,
                                   scored_df=scored_df, trajectory_df=trajectory_df, bundles=bundles,
                                   analogue_index=analogue_index)

    ev_col, dec_col = st.columns([1.3, 1])
    with ev_col:
        st.markdown("##### Evidence View")
        st.markdown(project_brief(pkg2))
        st.markdown("---")
        st.markdown(decision_brief(pkg2))

    with dec_col:
        st.markdown("##### Administrator Actions")
        decision = st.selectbox("Decision", ["No action / continue monitoring", "Flag for ministry review",
                                              "Request updated contractor statement", "Escalate for site inspection",
                                              "Recommend re-tendering"])
        reasoning = st.text_area("Reasoning (for the decision record)")
        authority = st.text_input("Responsible authority", value="")
        if st.button("Record Decision", type="primary"):
            append_decision(dict(
                timestamp=datetime.now().isoformat(timespec="seconds"),
                project_id=pid2, decision=decision, reasoning=reasoning,
                evidence_used=f"composite_risk={pkg2['risk_evidence']['composite_risk_score']}, "
                              f"rag={pkg2['risk_evidence']['rag_status']}, trajectory={pkg2['risk_evidence']['trajectory']}",
                assigned_action=decision, authority=authority or "Unassigned",
            ))
            st.success("Decision recorded.")

    st.markdown("##### Decision Record Log (Stage 20) -- also serves as the Outcome Monitor's baseline (Stage 21)")
    log_df = load_decisions_log()
    if log_df.empty:
        st.caption("No decisions recorded yet.")
    else:
        st.dataframe(log_df.sort_values("timestamp", ascending=False), hide_index=True, use_container_width=True)
        st.caption("Stage 21/22 (Outcome Monitor & Feedback Intelligence): on each future PAIMANA refresh, "
                   "re-run this pipeline and compare a decided project's new trajectory against this baseline "
                   "to learn whether the assigned action improved or worsened outcomes.")
