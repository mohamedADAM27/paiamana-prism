"""
Stage 3 of the pipeline: Canonical Project Model.

Loads the raw master + monthly snapshot CSVs and joins them into one canonical
long-format panel (one row per project per reporting month) with a stable schema,
regardless of which upstream fields were present/missing in a given snapshot.
"""
import os
import pandas as pd

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MASTER_PATH = os.path.join(ROOT_DIR, "data", "raw", "project_master.csv")
MONTHLY_PATH = os.path.join(ROOT_DIR, "data", "raw", "monthly_snapshots.csv")


def load_canonical() -> pd.DataFrame:
    master = pd.read_csv(MASTER_PATH, parse_dates=["start_date", "original_completion", "revised_completion"])
    monthly = pd.read_csv(MONTHLY_PATH, parse_dates=["report_month", "revised_completion"])

    monthly = monthly.rename(columns={"revised_completion": "revised_completion_snapshot"})
    df = monthly.merge(
        master.drop(columns=["revised_cost_cr", "revised_completion"]),
        on="project_id", how="left", suffixes=("", "_master"),
    )
    df = df.sort_values(["project_id", "report_month"]).reset_index(drop=True)

    df["target_completion"] = df["original_completion"]
    df["revised_completion"] = df["revised_completion_snapshot"]
    df = df.drop(columns=["revised_completion_snapshot"])

    # canonical derived fields expected by every downstream engine
    df["month_index"] = df.groupby("project_id").cumcount()
    df["as_of"] = df["report_month"]
    return df


if __name__ == "__main__":
    d = load_canonical()
    print(d.shape)
    print(d.head())
