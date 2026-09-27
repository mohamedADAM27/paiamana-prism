"""
Stage 12 of the pipeline: Historical Analogue Engine.

Finds the most similar past/other projects to a given project (by sector, cost
scale, cost growth, schedule slippage) using k-nearest-neighbours, and surfaces
their outcomes -- "projects like this one typically saw X% cost growth and Y
months' delay" -- as grounding evidence for risk assessments and the assistant.
"""
import numpy as np
import pandas as pd
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler

ANALOGUE_FEATURES = ["original_cost_cr", "cost_growth_pct", "schedule_slippage_months", "completion_gap_pct"]


def build_analogue_index(state_df: pd.DataFrame):
    df = state_df.dropna(subset=ANALOGUE_FEATURES).reset_index(drop=True)
    scaler = StandardScaler()
    X = scaler.fit_transform(df[ANALOGUE_FEATURES])
    nn = NearestNeighbors(n_neighbors=min(6, len(df)))
    nn.fit(X)
    return dict(df=df, scaler=scaler, nn=nn)


def find_analogues(index: dict, project_id: str, sector_filter: bool = True, k: int = 5) -> pd.DataFrame:
    df, scaler, nn = index["df"], index["scaler"], index["nn"]
    if project_id not in df["project_id"].values:
        return pd.DataFrame()
    row_idx = df.index[df["project_id"] == project_id][0]
    X = scaler.transform(df[ANALOGUE_FEATURES])
    distances, neighbor_idxs = nn.kneighbors(X[[row_idx]], n_neighbors=min(k + 1, len(df)))
    result_idxs = [i for i in neighbor_idxs[0] if i != row_idx][:k]
    result = df.iloc[result_idxs].copy()
    result["similarity_distance"] = distances[0][[list(neighbor_idxs[0]).index(i) for i in result_idxs]]

    if sector_filter:
        target_sector = df.loc[row_idx, "sector"]
        same_sector = result[result["sector"] == target_sector]
        if len(same_sector) >= 2:
            result = same_sector

    return result[["project_id", "sector", "ministry", "original_cost_cr", "cost_growth_pct",
                    "schedule_slippage_months", "completion_gap_pct", "status", "similarity_distance"]]


def analogue_summary(analogues: pd.DataFrame) -> dict:
    if analogues.empty:
        return {}
    return dict(
        n_analogues=len(analogues),
        median_cost_growth_pct=round(float(analogues["cost_growth_pct"].median()), 1),
        median_slippage_months=round(float(analogues["schedule_slippage_months"].median()), 1),
        pct_over_25_cost_growth=round(float((analogues["cost_growth_pct"] > 25).mean() * 100), 1),
    )


if __name__ == "__main__":
    from canonical import load_canonical
    from state_engine import compute_state

    s = compute_state(load_canonical())
    idx = build_analogue_index(s)
    pid = s["project_id"].iloc[10]
    analogues = find_analogues(idx, pid)
    print(f"Analogues for {pid}:")
    print(analogues)
    print(analogue_summary(analogues))
