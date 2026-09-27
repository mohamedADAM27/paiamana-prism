# PAIMANA AI Monitoring -- Prototype

A working prototype for **SIH Problem Statement 26103** (MoSPI/IPMD): an AI-powered
predictive analytics and early-warning platform for the PAIMANA/OCMS infrastructure
project portfolio, implementing the pipeline described in
`paimana_ocms_data_pipeline.pdf`.

## Why synthetic data

The real PAIMANA portal (`paimana-proj.mospi.gov.in`) is a live government system
with no public bulk-download or API access. To build and demonstrate the full
pipeline, `generate_synthetic_data.py` produces a statistically realistic panel
dataset (350 projects x up to ~24-190 monthly snapshots) that mirrors the CUF
(Common Upload Form) fields described in the problem statement -- cost, schedule,
physical progress, remarks -- with **injected data-quality issues** (missing
fields, contradictions, stale reporting, mid-life cost/schedule revisions) so the
Data Trust Engine has real work to do, and three **synthetic non-CUF variables**
(contractor credit score, land-acquisition friction, weather/geopolitical risk) to
support the CUF-gap analysis requested in ps.md section 4.3.

Swapping in real PAIMANA exports only requires matching the schema in
`data/raw/project_master.csv` and `data/raw/monthly_snapshots.csv` -- every
downstream module reads from the canonical model in `src/canonical.py`, not from
the generator.

## Quickstart

```bash
pip install -r requirements.txt
python generate_synthetic_data.py     # writes data/raw/*.csv
streamlit run app.py                  # opens the dashboard at localhost:8501
```

## Architecture -- pipeline stage -> module

| Pipeline stage (from the PDF) | Module | Notes |
| --- | --- | --- |
| 1-2. Ingestion / Document extraction | `generate_synthetic_data.py` | Synthetic CUF-shaped panel (see above) |
| 3. Canonical Project Model | `src/canonical.py` | Joins master + monthly into one long panel |
| 4. Data Trust Engine | `src/data_trust.py` | Missingness, contradictions, staleness, consistency audit, confidence score |
| 5. Project State Engine | `src/state_engine.py` | Cost / schedule / execution state per project |
| 6. Risk Engine | `src/risk_engine.py` | Gradient-boosting classifiers for cost/schedule/execution risk (R1-R3) |
| 7-8. Trajectory Intelligence / Early Warning | `src/trajectory.py` | Risk trend classification + 3/6/12-month warnings |
| 9. Explainability Engine | `src/explainability.py` | Global + local (occlusion-based, SHAP-style) driver attribution |
| 10. Forecast Engine | `src/forecasting.py` | Trend-based cost/progress forecast with confidence bands |
| 11. Model Benchmark | `src/risk_engine.py::cuf_gap_analysis` + dashboard tab | ML vs logistic-regression baseline, per ps.md dimension 2 |
| 12. Historical Analogue Engine | `src/historical_analogue.py` | k-NN similar-project retrieval |
| 13-14. Intervention Priority / Systemic Intelligence | `src/intervention.py` | Priority Attention Index, bottleneck detector, sector fingerprint, CUF sufficiency |
| 15. Evidence Intelligence | `src/evidence.py` | Assembles one evidence package per project (single source of truth) |
| 16. Grounded LLM Engine | `src/assistant.py` | Template-based grounded Q&A over the evidence package (zero hallucination; swappable for a local Ollama model) |
| 17. Scenario Analysis | `src/scenario.py` | Do-Nothing / Intervention A / Intervention B trend projections, explicitly **without causal claims** |
| 18-22. Decision Workspace / Administrator / Decision Record / Outcome Monitor / Feedback | `app.py` (Decision Workspace tab) | Records decisions to `data/processed/decisions_log.csv` as the baseline for future outcome comparison |

`src/pipeline.py` wires stages 3-17 together into one `run_pipeline()` call, cached
by Streamlit so the dashboard only recomputes when the underlying data changes.

## Addressing ps.md's technical dimensions

1. **Statistical & predictive modeling** -- cost/schedule/execution risk models
   trained on early-life snapshots to predict eventual outcomes (Stage 6).
2. **AI/ML vs conventional statistics** -- every risk model is benchmarked against
   a logistic-regression baseline on held-out data (Model Benchmark tab).
3. **CUF field utility & variable gap analysis** -- `cuf_gap_analysis` explicitly
   measures the AUC uplift from adding non-CUF variables at an early project-life
   cutoff, and the dashboard reports the finding honestly (including when the
   uplift is inconclusive at current sample size).

## Known limitations (be upfront about these in a demo)

- All data is synthetic; absolute performance numbers (AUC, etc.) will not
  transfer to the real PAIMANA dataset, which will be noisier and have different
  missingness patterns.
- The "LLM" assistant is template-based by design (fully offline, zero
  hallucination) rather than a wired-up Llama/Mistral model -- `src/assistant.py`
  documents how to substitute a local Ollama call while keeping the evidence
  package as the grounding source.
- Scenario analysis is explicitly a trend-multiplier projection, not a causal
  effect estimate (matches the pipeline diagram's own caveat).
