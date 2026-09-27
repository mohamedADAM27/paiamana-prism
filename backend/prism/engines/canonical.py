"""Canonical Project Model: joins the raw CUF exports into one monthly panel."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from prism.config import settings
from prism.engines.remarks import classify_series

MASTER_FILE = "project_master.csv"
MONTHLY_FILE = "monthly_snapshots.csv"
MACRO_FILE = "macro_indicators.csv"
INTERVENTIONS_FILE = "interventions_history.csv"

REQUIRED_MASTER = {"project_id", "project_name", "ministry", "sector", "state", "start_date",
                   "original_completion", "original_cost_cr"}
REQUIRED_MONTHLY = {"project_id", "report_month", "physical_progress_pct", "cumulative_expenditure_cr",
                    "revised_cost_cr", "revised_completion", "remarks"}


def raw_paths(raw_dir: Path | None = None) -> dict[str, Path]:
    raw_dir = Path(raw_dir or settings.raw_dir)
    return {"master": raw_dir / MASTER_FILE, "monthly": raw_dir / MONTHLY_FILE,
            "macro": raw_dir / MACRO_FILE, "interventions": raw_dir / INTERVENTIONS_FILE}


def load_raw(raw_dir: Path | None = None) -> dict[str, pd.DataFrame]:
    p = raw_paths(raw_dir)
    master = pd.read_csv(p["master"], parse_dates=["start_date", "original_completion"])
    monthly = pd.read_csv(p["monthly"], parse_dates=["report_month", "revised_completion"])
    missing = (REQUIRED_MASTER - set(master.columns)) | (REQUIRED_MONTHLY - set(monthly.columns))
    if missing:
        raise ValueError(f"Raw data is missing required CUF columns: {sorted(missing)}")
    macro = pd.read_csv(p["macro"], parse_dates=["month"]) if p["macro"].exists() else None
    iv = (pd.read_csv(p["interventions"], parse_dates=["intervention_month"])
          if p["interventions"].exists() else pd.DataFrame(
              columns=["project_id", "intervention_month", "action_type", "description", "authority"]))
    return {"master": master, "monthly": monthly, "macro": macro, "interventions": iv}


def build_canonical(raw: dict[str, pd.DataFrame]) -> pd.DataFrame:
    master, monthly, macro = raw["master"], raw["monthly"], raw["macro"]
    df = monthly.merge(master, on="project_id", how="inner", validate="many_to_one")
    df = df.sort_values(["project_id", "report_month"]).reset_index(drop=True)

    # Remarks are free text -> derive the bottleneck category ourselves.
    df["bottleneck"] = classify_series(df["remarks"])

    if macro is not None:
        df = df.merge(macro.rename(columns={"month": "report_month"}), on="report_month", how="left")
    for col, default in [("cci_yoy_pct", 5.0), ("contractor_credit_score", 60.0),
                         ("land_acquisition_friction_score", 40.0), ("weather_geopolitical_risk_index", 30.0)]:
        if col not in df.columns:
            df[col] = default
        df[col] = df[col].fillna(df[col].median() if df[col].notna().any() else default)

    for col in ("latitude", "longitude"):
        if col not in df.columns:
            df[col] = pd.NA
    df["month_index"] = df.groupby("project_id").cumcount()
    return df
