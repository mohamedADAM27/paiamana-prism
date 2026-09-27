"""
Stage 17 of the pipeline: Scenario Analysis Engine.

Projects three what-if paths from a project's current trend -- Do Nothing,
Intervention A (funding/velocity acceleration), Intervention B (re-mobilisation
after a corrective action, e.g. contractor replacement). These are simple,
transparent trend-multiplier projections, NOT causal estimates: the pipeline
diagram explicitly labels this "scenario comparison WITHOUT causal claims", and
that caveat is preserved here and must be shown in the UI.
"""
import numpy as np
import pandas as pd

SCENARIOS = {
    "do_nothing": dict(label="Do Nothing", velocity_multiplier=1.0, cost_growth_multiplier=1.0, mobilisation_delay=0),
    "intervention_a": dict(label="Intervention A: Expedite funding & remove utility/land blockers",
                            velocity_multiplier=1.35, cost_growth_multiplier=0.85, mobilisation_delay=0),
    "intervention_b": dict(label="Intervention B: Contractor replacement / re-tendering",
                            velocity_multiplier=1.6, cost_growth_multiplier=1.05, mobilisation_delay=3),
}


def project_scenario(group: pd.DataFrame, scenario_key: str, horizon_months: int = 12) -> dict:
    cfg = SCENARIOS[scenario_key]
    group = group.sort_values("report_month")
    progress = group["physical_progress_pct"].ffill().bfill().fillna(0).to_numpy(dtype=float)
    recent = progress[-6:] if len(progress) >= 2 else progress
    base_velocity = float((recent[-1] - recent[0]) / max(len(recent) - 1, 1)) if len(recent) >= 2 else 0.5
    base_velocity = max(base_velocity, 0.3)

    current_progress = float(progress[-1]) if len(progress) else 0.0
    delay = cfg["mobilisation_delay"]
    effective_velocity = base_velocity * cfg["velocity_multiplier"]

    path = []
    p = current_progress
    for m in range(1, horizon_months + 1):
        if m <= delay:
            pass  # mobilisation period: no progress
        else:
            p = min(100.0, p + effective_velocity)
        path.append(round(p, 2))

    months_to_completion = None
    for m, p in enumerate(path, start=1):
        if p >= 99.9:
            months_to_completion = m
            break

    last_cost = float(group["revised_cost_cr"].ffill().iloc[-1])
    original_cost = float(group["original_cost_cr"].iloc[-1]) if "original_cost_cr" in group.columns else last_cost
    remaining_growth_room = max(last_cost - original_cost, 0) * 0.3  # assume 30% further drift room absent intervention
    projected_final_cost = round(last_cost + remaining_growth_room * cfg["cost_growth_multiplier"], 1)

    return dict(
        scenario=cfg["label"], progress_path=path, months_to_completion=months_to_completion,
        projected_final_cost_cr=projected_final_cost, effective_velocity=round(effective_velocity, 3),
    )


def compare_scenarios(group: pd.DataFrame, horizon_months: int = 12) -> pd.DataFrame:
    rows = []
    for key in SCENARIOS:
        result = project_scenario(group, key, horizon_months)
        rows.append(dict(scenario=result["scenario"], months_to_completion=result["months_to_completion"],
                          projected_final_cost_cr=result["projected_final_cost_cr"]))
    df = pd.DataFrame(rows)
    df.attrs["disclaimer"] = ("Scenario comparison WITHOUT causal claims: these are illustrative trend "
                               "projections under assumed velocity/cost multipliers, not causal effect estimates. "
                               "They are meant to bound plausible outcomes for discussion, not to predict "
                               "the effect of a specific administrative action.")
    return df


if __name__ == "__main__":
    from canonical import load_canonical

    c = load_canonical()
    pid = c["project_id"].iloc[0]
    df = compare_scenarios(c[c["project_id"] == pid])
    print(df)
    print(df.attrs["disclaimer"])
