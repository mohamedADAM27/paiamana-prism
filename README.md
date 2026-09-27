# PAIMANA PRISM — Predictive Risk Intelligence for Smart Infrastructure Monitoring

**SIH 2026 · Problem Statement 26103** (MoSPI / IPMD, *Use case on web-based integrated project-monitoring platform*) · Theme: Smart Automation · Team **Cypher Knights**

PRISM is an AI decision-support layer that sits on top of PAIMANA/OCMS data. It does not change the existing monitoring system. PAIMANA reports a project's current status; PRISM adds:

* **Trusted data**: finds missing, stale, contradictory and anomalous CUF values *before* any prediction and gives every project a data-confidence score.
* **Early warnings**: calibrated probabilities of a **cost escalation**, **schedule slip** or **implementation stall** within **3, 6 and 12 months**.
* **Risk trajectory**: tracks how fast risk is changing (velocity) and whether that change is speeding up (acceleration), so a project that is quietly getting worse gets flagged before it turns red.
* **Explainable decision support**: combines SHAP drivers, statistical benchmarks, historical analogues, predicted final overrun ranges (P10/P50/P90), what-if scenarios and CUF sufficiency, then turns them into prioritised review pathways.
* **Portfolio intelligence**: finds recurring bottlenecks, shows which bottlenecks precede overruns, and gives ministry/sector/state fingerprints and contractor benchmarks.
* **Closed loop**: records administrative decisions and monitors risk afterwards against a control baseline of cases where no action was taken.
* **Air-gapped AI**: a local Ollama **Qwen 2.5 3B** answers questions using only an evidence package. A **grounding validator** then checks every number and citation in the answer.

```
PAIMANA/OCMS data ─► Data Trust ─► Point-in-time features ─► Risk models (XGBoost, 3 dims × 3 horizons)
        │                                                        │
        │                          Risk trajectory (velocity, acceleration) ◄┘
        │                                  │
        └──► Portfolio intelligence ◄── Early warnings · RAG · Priority index ──► Evidence packager ─► Qwen 2.5 3B + Grounding validator
                                           │
                                  Decision record ─► Outcome monitor (closed loop)
```

## Quick start (local)

Requirements: Python ≥ 3.11 and Node ≥ 20. [Ollama](https://ollama.com) is optional.

```bash
# 1. API (the first start generates data and trains every model, about 2 min; later starts load from cache)
cd backend
pip install -r requirements-dev.txt
uvicorn prism.api.main:app --port 8000        # docs at http://localhost:8000/docs

# 2. UI
cd ../frontend
npm install
npm run dev                                   # http://localhost:5173 (proxies /api to :8000)

# 3. (optional) local LLM
ollama pull qwen2.5:3b && ollama serve
```

Without Ollama, the assistant still works. It builds its answers directly from the evidence package, and they pass the same grounding validation.

Other useful commands:

```bash
python -m prism.data.generator --projects 700   # regenerate the synthetic dataset into data/raw/
python -m prism --force                          # retrain the full pipeline from the command line
python -m pytest                                 # backend test suite (from backend/)
```

### Docker

```bash
docker compose up --build        # UI http://localhost:8080 · API http://localhost:8000
```

The compose file runs Ollama, pulls `qwen2.5:3b` once, and connects the API to it. At air-gapped sites, pre-load the `ollama` volume.

## Using real PAIMANA exports

The portal has no public bulk download, so the repository ships a **simulation-based synthetic dataset** in `data/raw/`. To use real data, drop exports with these columns into `data/raw/`, or upload them via `POST /api/data/upload`, which validates them and retrains in the background:

| File | Required columns |
| --- | --- |
| `project_master.csv` | `project_id, project_name, ministry, sector, state, start_date, original_completion, original_cost_cr` (optional: `latitude, longitude, implementing_agency, contractor_name` and the non-CUF columns below) |
| `monthly_snapshots.csv` | `project_id, report_month, physical_progress_pct, cumulative_expenditure_cr, revised_cost_cr, revised_completion, remarks` (optional: `status`) |
| `macro_indicators.csv` *(optional)* | `month, cci_yoy_pct` |
| `interventions_history.csv` *(optional)* | `project_id, intervention_month, action_type, description, authority` |

Bottleneck categories come from the free-text `remarks` (`prism/engines/remarks.py`). PRISM never relies on a pre-labelled category column.

The simulator (`prism/data/generator.py`) produces 700 projects from 2010–2026 as monthly panels. Their portfolio cost escalation is about 15%, which matches PAIMANA's April 2026 figure of ₹37.13 → ₹42.78 lakh Cr. It includes:
* realistic precursors: bottleneck remarks appear before revisions, and spending runs ahead of physical progress before cost revisions;
* non-CUF drivers: contractor credit, land-acquisition friction, weather/geopolitical exposure and a construction-cost index;
* historical interventions, about 60% of which actually help;
* injected data defects.

## Tech stack (as proposed)

| Layer | Implementation |
| --- | --- |
| Data & statistics | Python, pandas, NumPy, SciPy, **statsmodels** (Holt damped-trend / ARIMA forecasting, OLS baseline) |
| Predictive ML | **XGBoost** (production), **HistGradientBoosting** (challenger), logistic regression (statistical baseline), **IsolationForest** (data anomalies), quantile GBM (overrun ranges) |
| Explainability | **SHAP** TreeExplainer, **permutation importance**, custom risk-trajectory engine |
| Backend | **FastAPI**, **Pydantic**, **Uvicorn**, SQLite (decision records) |
| LLM | **Ollama + Qwen 2.5 3B**, Evidence Packager, Grounding Validator |
| Frontend | **React**, **TypeScript**, **Tailwind CSS**, **Vite**, **Apache ECharts**, **Leaflet** |

## Repository layout

```
backend/prism/
  config.py                  thresholds, horizons, env-overridable settings (PRISM_*)
  data/generator.py          synthetic PAIMANA/OCMS simulator
  engines/canonical.py       canonical project model (joins raw exports)
  engines/remarks.py         bottleneck extraction from free-text remarks
  engines/trust.py           Data Trust engine (rules + IsolationForest, cleaning, confidence score)
  engines/features.py        point-in-time features + 3/6/12-month labels
  engines/risk_models.py     classifiers, benchmark, bootstrap significance, CUF sufficiency, lead times, quantile regressors
  engines/trajectory.py      risk velocity/acceleration, early warnings, RAG
  engines/explain.py         SHAP drivers
  engines/forecasting.py     statsmodels progress/expenditure forecasts, projected completion
  engines/analogues.py       stage-matched historical analogues
  engines/scenarios.py       what-if re-scoring (model sensitivity, not causal)
  engines/portfolio.py       systemic bottlenecks, fingerprints, contractor benchmarks
  engines/interventions.py   decision records + closed-loop outcome evaluation
  engines/evidence.py        Evidence Packager + review pathways
  engines/llm.py             Ollama client, Grounding Validator, deterministic grounded answers
  pipeline.py                orchestration + on-disk cache keyed by a data fingerprint
  api/main.py                REST API
backend/tests/               pytest suite (leakage check, grounding, API)
frontend/src/pages/          Overview · Early warnings · Projects · Project detail · Map · Intelligence ·
                             Interventions · Assistant · Model benchmark · Data trust
```

## Methodology notes

**Labels without look-ahead.** Each project-month gets features built only from data reported up to that month; a test verifies this by truncating the data. Labels look *h* months ahead:
* **Cost:** cost growth rises by at least 5 pp.
* **Schedule:** the revised completion date slips by at least 3 more months.
* **Implementation:** progress falls below 50% of the planned pace. The first 4 mobilisation months are excluded.

Windows that have not been observed yet are left unlabelled.

**Evaluation.** Projects (not rows) are split 60/15/25 into train, calibrate and test sets. Alert thresholds are chosen on the calibration split. 3-month (*Critical*) alerts use F0.7, which favours precision so urgent alerts are worth acting on; 6- and 12-month alerts use F1. All metrics are reported on unseen projects.

**AI/ML vs statistics** (ps.md dimension 2). XGBoost is compared with logistic regression using a project-clustered bootstrap: 95% CI and p-value on the AUC difference. Lead time (how many months before a real revision the alert first fires) and false-alarm rate are reported per model.

**CUF sufficiency** (dimension 3). The same algorithm and split are run with CUF fields only and with CUF plus non-CUF fields. This is reported overall and for the early stage of a project (under 35% of its schedule elapsed).

**RAG.** A project is **Red** if any of these hold:
* 3-month warnings in two or more dimensions;
* a 3-month warning on a deteriorating project;
* composite risk ≥ 45.

It is **Amber** if it has a 3- or 6-month warning, a velocity-drop anomaly, or composite risk ≥ 20. Otherwise it is **Green**.

**Priority Attention Index.** 40% severity, 20% momentum, 20% remaining financial exposure, 20% warning urgency.

### Results on the bundled synthetic data (held-out projects)

| | Result |
| --- | --- |
| Early-warning ROC-AUC (XGBoost) | 0.79–0.92 across the 9 dimension × horizon models |
| ML vs logistic regression | Significantly better for cost (all horizons, +0.07 to +0.08 AUC), 3-month schedule, and 3-month stall; **no significant difference** at longer schedule/stall horizons |
| Final cost-growth MAE | 6.2 pp (quantile GBM) vs 7.1 (OLS) vs 13.4 (naive "no further growth") |
| Final time-overrun MAE | 7.1 months vs 8.0 (OLS) vs 17.2 (naive) |
| CUF sufficiency | Non-CUF variables add **no significant** uplift in this simulation; the framework reports it honestly |

Seeds are fixed, so a retrain should reproduce these numbers. They describe the simulator, not the real portfolio. The purpose of the benchmark module is to run the same comparisons on real OCMS/PAIMANA history.

## Known limitations

* Everything is trained on synthetic data until real exports are connected. On synthetic templates the remarks classifier is trivially accurate; real narratives will need the lexicon extended, or the LLM used as a fallback classifier.
* The 80% quantile intervals for final overrun under-cover on held-out projects (about 50–57%). Treat them as indicative ranges.
* Scenario analysis and intervention effectiveness are **not causal estimates**, and the UI says so where they are shown.
* Map tiles come from OpenStreetMap. In an air-gapped deployment, point `TileLayer` at an internal tile server.
