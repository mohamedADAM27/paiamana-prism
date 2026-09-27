"""
Synthetic PAIMANA/OCMS-style data generator.

The real PAIMANA portal (paimana-proj.mospi.gov.in) is a live government system with
no public bulk-download/API access, so this prototype generates a statistically
realistic synthetic panel dataset that mirrors the CUF (Common Upload Form) fields
described in the problem statement: project identity, ministry/sector/state,
original vs revised cost, monthly expenditure, physical progress, target vs revised
completion dates, and free-text remarks -- plus injected data-quality issues
(missing fields, contradictions, stale reporting) so the Data Trust Engine (stage 4
of the pipeline) has real work to do.

Run: python generate_synthetic_data.py
Outputs:
  data/raw/project_master.csv     -- one row per project (static attributes)
  data/raw/monthly_snapshots.csv  -- one row per project per reporting month (panel)
"""
import numpy as np
import pandas as pd
from datetime import date
from dateutil.relativedelta import relativedelta

RNG = np.random.default_rng(42)
N_PROJECTS = 350
CURRENT_MONTH = date(2026, 4, 1)  # matches ps.md "as of April 2026"

MINISTRIES = [
    "Ministry of Road Transport & Highways", "Ministry of Railways", "Ministry of Power",
    "Ministry of Petroleum & Natural Gas", "Ministry of Coal", "Ministry of Steel",
    "Ministry of Mines", "Ministry of Shipping, Ports & Waterways", "Ministry of Civil Aviation",
    "Ministry of Jal Shakti", "Ministry of Housing & Urban Affairs", "Ministry of New & Renewable Energy",
    "Ministry of Telecommunications", "Ministry of Atomic Energy", "Ministry of Chemicals & Fertilizers",
    "Ministry of Rural Development", "Ministry of Agriculture & Farmers Welfare",
]

SECTOR_BY_MINISTRY = {
    "Ministry of Road Transport & Highways": ["National Highways", "Expressways", "Bridges"],
    "Ministry of Railways": ["Rail Lines - Doubling", "Rail Lines - Gauge Conversion", "Rail Electrification"],
    "Ministry of Power": ["Thermal Power", "Transmission Lines", "Hydro Power"],
    "Ministry of Petroleum & Natural Gas": ["Pipelines", "Refineries"],
    "Ministry of Coal": ["Coal Mining"],
    "Ministry of Steel": ["Steel Plants"],
    "Ministry of Mines": ["Mineral Mining"],
    "Ministry of Shipping, Ports & Waterways": ["Ports", "Inland Waterways"],
    "Ministry of Civil Aviation": ["Airports"],
    "Ministry of Jal Shakti": ["Irrigation", "Water Supply", "River Linking"],
    "Ministry of Housing & Urban Affairs": ["Urban Infrastructure", "Metro Rail"],
    "Ministry of New & Renewable Energy": ["Solar Power", "Wind Power"],
    "Ministry of Telecommunications": ["Telecom Infrastructure"],
    "Ministry of Atomic Energy": ["Nuclear Power"],
    "Ministry of Chemicals & Fertilizers": ["Fertilizer Plants"],
    "Ministry of Rural Development": ["Rural Connectivity"],
    "Ministry of Agriculture & Farmers Welfare": ["Agri Infrastructure"],
}

STATES = [
    "Andhra Pradesh", "Assam", "Bihar", "Chhattisgarh", "Gujarat", "Haryana", "Jharkhand",
    "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Odisha", "Punjab", "Rajasthan",
    "Tamil Nadu", "Telangana", "Uttar Pradesh", "Uttarakhand", "West Bengal", "Multi-State",
]

BOTTLENECK_TEMPLATES = {
    "land_acquisition": "Delay in land acquisition / Right-of-Way handover from state authorities.",
    "forest_clearance": "Pending forest / environmental clearance for balance stretch.",
    "contractor_default": "Slow progress due to contractor's poor financial health / plant & machinery shortage.",
    "funding_delay": "Delay in release of funds impacting cash flow to contractor.",
    "utility_shifting": "Shifting of utilities (power/telecom/water lines) held up statutory clearances.",
    "litigation": "Matter sub-judice; work stalled pending court order.",
    "geological_surprise": "Unforeseen geological / geotechnical conditions encountered during execution.",
    "covid_legacy": "Residual impact of past disruption on labour availability.",
    "none": "Project progressing as per revised schedule; no major impediment reported.",
}
BOTTLENECK_KEYS = list(BOTTLENECK_TEMPLATES.keys())

ARCHETYPES = ["smooth", "moderate_slip", "severe_overrun", "rapid_deterioration"]
ARCHETYPE_WEIGHTS = [0.22, 0.38, 0.25, 0.15]


def month_range(start: date, end: date):
    months = []
    cur = date(start.year, start.month, 1)
    while cur <= end:
        months.append(cur)
        cur = cur + relativedelta(months=1)
    return months


def s_curve_progress(n_months, total_months, noise_scale, stall_after=None):
    """Generate a cumulative physical-progress S-curve (0-100) over n_months."""
    x = np.linspace(-3, 3, max(total_months, 2))
    logistic = 100 / (1 + np.exp(-x))
    logistic = np.clip(logistic, 0, 100)
    progress = logistic[:n_months] if n_months <= len(logistic) else np.concatenate(
        [logistic, np.full(n_months - len(logistic), logistic[-1])]
    )
    progress = progress + RNG.normal(0, noise_scale, size=n_months)
    progress = np.maximum.accumulate(np.clip(progress, 0, 100))  # monotonic-ish
    if stall_after is not None and n_months > stall_after:
        stall_level = progress[stall_after]
        progress[stall_after:] = stall_level + RNG.normal(0, 0.3, size=n_months - stall_after).cumsum() * 0.1
        progress = np.clip(np.maximum.accumulate(progress), 0, 99)
    return np.clip(progress, 0, 100)


def build_project(pid):
    ministry = RNG.choice(MINISTRIES)
    sector = RNG.choice(SECTOR_BY_MINISTRY[ministry])
    state_ = RNG.choice(STATES)
    original_cost = float(np.round(np.exp(RNG.normal(np.log(400), 0.9)) + 150, 1))
    original_cost = min(original_cost, 60000)
    planned_duration_months = int(np.clip(RNG.normal(18 + original_cost / 120, 8), 12, 96))
    start_date = CURRENT_MONTH - relativedelta(months=int(RNG.integers(6, 120)))
    original_completion = start_date + relativedelta(months=planned_duration_months)

    archetype = RNG.choice(ARCHETYPES, p=ARCHETYPE_WEIGHTS)
    elapsed_months = min((CURRENT_MONTH.year - start_date.year) * 12 + (CURRENT_MONTH.month - start_date.month),
                          200)
    history_months = max(elapsed_months, 1)

    if archetype == "smooth":
        cost_growth_final = RNG.uniform(0.0, 0.08)
        slip_months_final = int(RNG.integers(0, 4))
        noise = 1.2
        stall = None
        bottleneck_p = [0.75] + [0.25 / (len(BOTTLENECK_KEYS) - 1)] * (len(BOTTLENECK_KEYS) - 1)
    elif archetype == "moderate_slip":
        cost_growth_final = RNG.uniform(0.08, 0.30)
        slip_months_final = int(RNG.integers(4, 18))
        noise = 2.0
        stall = None
        bottleneck_p = None
    elif archetype == "severe_overrun":
        cost_growth_final = RNG.uniform(0.30, 0.90)
        slip_months_final = int(RNG.integers(18, 48))
        noise = 2.8
        stall = None
        bottleneck_p = None
    else:  # rapid_deterioration -- was fine, recently stalled
        cost_growth_final = RNG.uniform(0.15, 0.55)
        slip_months_final = int(RNG.integers(10, 30))
        noise = 2.0
        stall = max(history_months - int(RNG.integers(2, 5)), 1)
        bottleneck_p = None

    revised_completion = original_completion + relativedelta(months=slip_months_final)
    revised_cost = round(original_cost * (1 + cost_growth_final), 2)
    total_span_months = max(planned_duration_months + slip_months_final, history_months, 2)

    progress_series = s_curve_progress(history_months, total_span_months, noise, stall)

    revision_count = 0
    if cost_growth_final > 0.05:
        revision_count = 1
    if cost_growth_final > 0.25:
        revision_count = int(RNG.integers(2, 4))

    # Revisions are formally sanctioned events that land partway through execution --
    # NOT known from day one. We schedule them at random points (25%-90% of elapsed
    # history) and step cost/completion-date up to their final values only as each
    # event fires, so early snapshots genuinely do not leak the final outcome.
    if revision_count > 0 and history_months > 2:
        event_month_fracs = sorted(RNG.uniform(0.25, 0.90, size=revision_count))
        revision_month_idxs = [max(1, min(int(f * history_months), history_months - 1)) for f in event_month_fracs]
    else:
        revision_month_idxs = []

    # Non-CUF supplementary variables (ps.md item 4.3): not collected on the official
    # Common Upload Form today, but hypothesised to carry incremental predictive signal.
    # Generated correlated with the (otherwise hidden-at-prediction-time) risk archetype
    # so the benchmark can measure the real uplift they would add over CUF-only fields.
    archetype_risk_level = {"smooth": 0.0, "moderate_slip": 0.35, "severe_overrun": 0.75, "rapid_deterioration": 0.65}[archetype]
    contractor_credit_score = float(np.clip(RNG.normal(75 - archetype_risk_level * 40, 8), 20, 100))
    land_acquisition_friction_score = float(np.clip(RNG.normal(20 + archetype_risk_level * 55, 12), 0, 100))
    weather_geopolitical_risk_index = float(np.clip(RNG.normal(15 + archetype_risk_level * 35, 15), 0, 100))

    return dict(
        project_id=f"OCMS-{pid:05d}",
        project_name=f"{sector} Project {pid}",
        ministry=ministry, sector=sector, state=state_,
        implementing_agency=f"{ministry.split()[-1]} Corp {RNG.integers(1, 20)}",
        contractor_name=f"Contractor-{RNG.integers(100, 999)}",
        start_date=start_date, original_completion=original_completion,
        revised_completion=revised_completion,
        original_cost_cr=original_cost, revised_cost_cr=revised_cost,
        revision_count=revision_count, archetype=archetype,
        progress_series=progress_series, history_months=history_months,
        bottleneck_p=bottleneck_p, revision_month_idxs=revision_month_idxs,
        contractor_credit_score=round(contractor_credit_score, 1),
        land_acquisition_friction_score=round(land_acquisition_friction_score, 1),
        weather_geopolitical_risk_index=round(weather_geopolitical_risk_index, 1),
    )


def _stepped_value_at(month_idx, event_idxs, original_val, final_val):
    """Step from original_val to final_val as each revision event fires (equal increments)."""
    n_events = len(event_idxs)
    if n_events == 0:
        return original_val
    n_fired = sum(1 for e in event_idxs if month_idx >= e)
    if n_fired == 0:
        return original_val
    return original_val + (final_val - original_val) * (n_fired / n_events)


def build_monthly_rows(project):
    rows = []
    months = month_range(project["start_date"], project["start_date"] + relativedelta(months=project["history_months"] - 1))
    prog = project["progress_series"]
    total_exp = project["revised_cost_cr"] * (prog / 100.0) * RNG.uniform(0.97, 1.05, size=len(prog))
    total_exp = np.maximum.accumulate(np.round(total_exp, 2))

    event_idxs = project["revision_month_idxs"]

    for i, m in enumerate(months):
        pct = float(np.round(prog[i], 2))
        exp = float(total_exp[i])
        reported_cost = round(_stepped_value_at(i, event_idxs, project["original_cost_cr"], project["revised_cost_cr"]), 2)

        # step the reported completion date the same way, in whole months
        orig_slip_total = (project["revised_completion"].year - project["original_completion"].year) * 12 + \
                           (project["revised_completion"].month - project["original_completion"].month)
        n_events = len(event_idxs)
        n_fired = sum(1 for e in event_idxs if i >= e) if n_events else 0
        slip_so_far = int(round(orig_slip_total * (n_fired / n_events))) if n_events else 0
        reported_completion = project["original_completion"] + relativedelta(months=slip_so_far)

        if project["bottleneck_p"] is not None:
            key = RNG.choice(BOTTLENECK_KEYS, p=project["bottleneck_p"])
        else:
            # struggling archetypes -> mostly real bottlenecks, weighted by how late in life
            frac = i / max(len(months) - 1, 1)
            weights = np.array([0.05 if k == "none" else 1.0 for k in BOTTLENECK_KEYS])
            weights = weights / weights.sum()
            key = RNG.choice(BOTTLENECK_KEYS, p=weights) if frac > 0.3 else "none"
        rows.append(dict(
            project_id=project["project_id"],
            report_month=m.isoformat(),
            physical_progress_pct=pct,
            cumulative_expenditure_cr=exp,
            revised_cost_cr=reported_cost,
            revised_completion=reported_completion.isoformat(),
            status="Completed" if pct >= 99.5 else "Ongoing",
            remarks=BOTTLENECK_TEMPLATES[key],
            bottleneck_category=key,
        ))
    return rows


def inject_data_quality_issues(monthly_df, master_df):
    monthly_df = monthly_df.copy()
    n = len(monthly_df)

    # 1. Missingness: null out non-critical fields on ~7% of rows
    for col in ["cumulative_expenditure_cr", "physical_progress_pct", "remarks"]:
        idx = RNG.choice(n, size=int(n * 0.07), replace=False)
        monthly_df.loc[monthly_df.index[idx], col] = np.nan

    # 2. Contradictions: expenditure exceeding revised cost on ~1.5% of rows
    idx = RNG.choice(n, size=int(n * 0.015), replace=False)
    monthly_df.loc[monthly_df.index[idx], "cumulative_expenditure_cr"] *= RNG.uniform(1.1, 1.4)

    # 3. Contradictions: progress regressing month-to-month on ~2% of rows (data entry error)
    idx = RNG.choice(n, size=int(n * 0.02), replace=False)
    monthly_df.loc[monthly_df.index[idx], "physical_progress_pct"] *= RNG.uniform(0.5, 0.85)

    # 4. Staleness: randomly drop the most recent 1-3 reporting months for ~10% of projects
    stale_projects = RNG.choice(master_df["project_id"].unique(),
                                 size=int(master_df["project_id"].nunique() * 0.10), replace=False)
    drop_idx = []
    for pid in stale_projects:
        p_rows = monthly_df[monthly_df["project_id"] == pid].sort_values("report_month")
        n_drop = int(RNG.integers(1, 4))
        drop_idx.extend(p_rows.index[-n_drop:].tolist())
    monthly_df = monthly_df.drop(index=drop_idx).reset_index(drop=True)

    return monthly_df


def main():
    projects = [build_project(i + 1) for i in range(N_PROJECTS)]

    master_rows = []
    all_monthly = []
    for p in projects:
        master_rows.append({k: v for k, v in p.items() if k not in ("progress_series", "bottleneck_p", "revision_month_idxs")})
        all_monthly.extend(build_monthly_rows(p))

    master_df = pd.DataFrame(master_rows)
    monthly_df = pd.DataFrame(all_monthly)
    monthly_df = inject_data_quality_issues(monthly_df, master_df)

    master_df = master_df.drop(columns=["history_months"])
    master_df.to_csv("data/raw/project_master.csv", index=False)
    monthly_df.to_csv("data/raw/monthly_snapshots.csv", index=False)
    print(f"Wrote {len(master_df)} projects and {len(monthly_df)} monthly snapshot rows.")
    print(master_df["archetype"].value_counts())


if __name__ == "__main__":
    main()
