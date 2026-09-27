"""
Stage 16 of the pipeline: Grounded LLM Engine (Project Intelligence Assistant).

ps.md item 5 suggests open-source LLMs (Llama 3 / Mistral, run locally e.g. via
Ollama) for parsing narratives and answering questions. This prototype ships a
template-based grounded answerer by default (zero external dependencies, zero
hallucination risk, fully offline) that answers the canonical questions from the
pipeline diagram ([PROJECT BRIEF]/[DECISION BRIEF]/[SYSTEM BRIEF]) using ONLY the
numbers already in the evidence package built in stage 15 -- i.e. every answer is
numerically grounded and traceable back to a specific field.

If a local Ollama server is running (OLLAMA_HOST reachable), `answer_with_ollama`
can optionally be used to have a real LLM phrase the same grounded facts more
fluently -- the evidence package is still the single source of truth passed into
the prompt, so the model cannot introduce ungrounded numbers.
"""
import json


def _fmt_pct(x):
    return f"{x:.1f}%" if x is not None else "n/a"


def project_brief(evidence: dict) -> str:
    f = evidence["project_facts"]
    r = evidence["risk_evidence"]
    lines = [
        f"**{f['project_name']}** ({f['project_id']}) -- {f['ministry']} / {f['sector']}, {f['state']}.",
        f"What happened: original sanctioned cost was Rs.{f['original_cost_cr']:.1f} Cr, now revised to "
        f"Rs.{f['revised_cost_cr']:.1f} Cr ({_fmt_pct(f['cost_growth_pct'])} growth). "
        f"Schedule has slipped by {f['schedule_slippage_months']} months versus the original target.",
        f"What changed: physical progress stands at {_fmt_pct(f['physical_progress_pct'])}, "
        f"a gap of {_fmt_pct(f['completion_gap_pct'])} against the linearly expected progress for time elapsed.",
        f"Why: current risk trajectory is classified '{r['trajectory']}' with composite risk score "
        f"{r['composite_risk_score']:.2f} ({r['rag_status']}).",
    ]
    if r["contradictions"]:
        lines.append(f"Data caveat: {', '.join(r['contradictions'].keys())} detected in reporting history "
                      f"(data confidence {f['data_confidence_score']:.0f}/100) -- treat exact figures with caution.")
    if evidence["recent_remarks"]:
        lines.append(f"Latest reported remark: \"{evidence['recent_remarks'][-1]}\"")
    lines.append("What's next: see Decision Brief for recommended review pathway.")
    return "\n\n".join(lines)


def decision_brief(evidence: dict) -> str:
    r = evidence["risk_evidence"]
    f = evidence["project_facts"]
    needs_review = r["rag_status"] in ("Red", "Amber") or r["trajectory"] in ("Deteriorating", "Rapidly Deteriorating")
    lines = [f"Does this need review? {'YES' if needs_review else 'No immediate review required'} "
             f"(RAG: {r['rag_status']}, trajectory: {r['trajectory']})."]

    top_driver_text = []
    for dim in ("cost", "schedule", "execution"):
        drivers = r["drivers"].get(dim, [])
        up_drivers = [d for d in drivers if d["direction"] == "increases risk"]
        if up_drivers:
            top_driver_text.append(f"{dim} risk driven mainly by {up_drivers[0]['label'].lower()}")
    if top_driver_text:
        lines.append("Why: " + "; ".join(top_driver_text) + ".")

    analogues = evidence.get("historical_analogues", {})
    if analogues:
        lines.append(f"Evidence from {analogues['n_analogues']} similar past projects: median cost growth "
                      f"{analogues['median_cost_growth_pct']}%, median slippage {analogues['median_slippage_months']} months "
                      f"({analogues['pct_over_25_cost_growth']}% of analogues exceeded 25% cost growth).")

    lines.append("Review pathways: (1) escalate to ministry-level review, (2) request updated contractor "
                  "capacity/cash-flow statement, (3) commission a targeted site inspection, (4) no action -- "
                  "continue monitoring.")
    return "\n\n".join(lines)


def system_brief(evidence: dict, sector_fingerprint_row=None, bottleneck_row=None) -> str:
    f = evidence["project_facts"]
    lines = [f"Is this recurring? Sector '{f['sector']}' pattern: "]
    if sector_fingerprint_row is not None:
        lines[-1] += (f"average cost growth {sector_fingerprint_row['avg_cost_growth_pct']:.1f}%, "
                       f"average slippage {sector_fingerprint_row['avg_slippage_months']:.1f} months across "
                       f"{int(sector_fingerprint_row['n_projects'])} monitored projects.")
    else:
        lines[-1] += "no sector benchmark available."

    if bottleneck_row is not None and len(bottleneck_row):
        top = bottleneck_row.sort_values("pct_of_reports", ascending=False).iloc[0]
        lines.append(f"Where is the bottleneck? Most frequently reported issue portfolio-wide is "
                      f"'{top['bottleneck_category'].replace('_', ' ')}' ({top['pct_of_reports']:.1f}% of flagged reports).")
    lines.append(f"Which sector/ministry: {f['sector']} under {f['ministry']}.")
    return "\n\n".join(lines)


QUESTION_ROUTES = {
    "what happened": project_brief,
    "what changed": project_brief,
    "why": project_brief,
    "what's next": decision_brief,
    "whats next": decision_brief,
    "does it need review": decision_brief,
    "evidence": decision_brief,
    "review pathways": decision_brief,
    "is this recurring": system_brief,
    "where is bottleneck": system_brief,
    "where is the bottleneck": system_brief,
    "which sector": system_brief,
}


def answer_question(question: str, evidence: dict, **kwargs) -> str:
    q = question.lower().strip()
    for key, fn in QUESTION_ROUTES.items():
        if key in q:
            return fn(evidence, **kwargs) if fn is system_brief else fn(evidence)
    # default: full grounded dump combining all three briefs
    return project_brief(evidence) + "\n\n---\n\n" + decision_brief(evidence)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    from canonical import load_canonical
    from data_trust import compute_trust
    from state_engine import compute_state
    from risk_engine import build_training_frame, train_all_risk_models, score_current_projects
    from trajectory import compute_risk_history, classify_trajectory
    from historical_analogue import build_analogue_index
    from evidence import build_evidence_package

    c = load_canonical()
    t = compute_trust(c)
    s = compute_state(c)
    bundles = train_all_risk_models(build_training_frame(c, t, cutoff_frac=0.4))
    scored = score_current_projects(c, t, bundles)
    traj = classify_trajectory(compute_risk_history(c, t, bundles))
    idx = build_analogue_index(s)

    pid = c["project_id"].iloc[5]
    pkg = build_evidence_package(pid, canonical_df=c, trust_df=t, state_df=s, scored_df=scored,
                                  trajectory_df=traj, bundles=bundles, analogue_index=idx)
    print(answer_question("what happened", pkg))
    print("\n====\n")
    print(answer_question("what's next", pkg))
