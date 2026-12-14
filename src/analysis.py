"""Step 4: Run analytical SQL queries, compute quantile metrics, and export CSVs."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from src.config import ProjectConfig, load_config
from src.quality import parse_named_queries


def compute_resolution_stats(
    closed_df: pd.DataFrame,
    volume_df: pd.DataFrame,
    group_cols: list[str],
    quantiles: tuple[float, ...],
) -> pd.DataFrame:
    """Aggregate median, P90, and mean resolution hours alongside volume and backlog.

    Using median and 90th percentile instead of mean alone prevents extreme long-tail
    backlog clearances from hiding typical agency turnaround times.
    """
    if closed_df.empty:
        agg_df = pd.DataFrame(
            columns=group_cols
            + ["valid_closed_cases", "median_resolution_hours", "p90_resolution_hours", "mean_resolution_hours"]
        )
    else:
        grouped = closed_df.groupby(group_cols)["resolution_hours"]
        q50 = quantiles[0] if len(quantiles) > 0 else 0.50
        q90 = quantiles[1] if len(quantiles) > 1 else 0.90

        agg_df = pd.DataFrame(
            {
                "valid_closed_cases": grouped.count(),
                "median_resolution_hours": grouped.quantile(q50).round(2),
                "p90_resolution_hours": grouped.quantile(q90).round(2),
                "mean_resolution_hours": grouped.mean().round(2),
            }
        ).reset_index()

    merged = volume_df.merge(agg_df, on=group_cols, how="left")
    merged["valid_closed_cases"] = merged["valid_closed_cases"].fillna(0).astype(int)
    return merged.sort_values("total_requests", ascending=False).reset_index(drop=True)


def build_disposition_summary(disposition_by_agency: pd.DataFrame) -> pd.DataFrame:
    """Roll up agency-level disposition counts into overall counts and shares."""
    summary = (
        disposition_by_agency.groupby("disposition_category", as_index=False)["case_count"]
        .sum()
        .sort_values("case_count", ascending=False)
        .reset_index(drop=True)
    )
    total = int(summary["case_count"].sum())
    summary["pct_of_total"] = (summary["case_count"] * 100.0 / total).round(2) if total else 0.0
    return summary


def run_analysis(cfg: ProjectConfig | None = None) -> dict[str, pd.DataFrame]:
    """Execute SQL analyses, compute config-driven quantiles, and save CSV tables."""
    cfg = cfg or load_config()
    cfg.processed_dir.mkdir(parents=True, exist_ok=True)
    queries = parse_named_queries(cfg.sql_dir / "analysis.sql")

    conn = sqlite3.connect(cfg.db_path)
    try:
        closed_df = pd.read_sql_query(queries["valid_closed_cases"], conn)
        agency_vol = pd.read_sql_query(queries["agency_volume_backlog"], conn)
        complaint_vol = pd.read_sql_query(queries["complaint_volume_backlog"], conn)
        weekly_df = pd.read_sql_query(queries["weekly_trends"], conn)
        daily_df = pd.read_sql_query(queries["daily_trends"], conn)
        disp_agency_df = pd.read_sql_query(queries["disposition_by_agency"], conn)
    finally:
        conn.close()

    resolution_by_agency = compute_resolution_stats(
        closed_df, agency_vol, ["agency"], cfg.quantiles
    )
    resolution_by_complaint = compute_resolution_stats(
        closed_df, complaint_vol, ["agency", "complaint_type"], cfg.quantiles
    )
    resolution_by_complaint["meets_min_sample"] = (
        resolution_by_complaint["valid_closed_cases"] >= cfg.min_group_cases
    )

    disposition_summary = build_disposition_summary(disp_agency_df)

    outputs: dict[str, pd.DataFrame] = {
        "resolution_by_agency.csv": resolution_by_agency,
        "resolution_by_complaint_type.csv": resolution_by_complaint,
        "weekly_trends.csv": weekly_df,
        "daily_trends.csv": daily_df,
        "disposition_summary.csv": disposition_summary,
        "disposition_by_agency.csv": disp_agency_df,
    }

    for filename, df in outputs.items():
        df.to_csv(cfg.processed_dir / filename, index=False)

    _print_summary(outputs, cfg.min_group_cases, cfg.processed_dir)
    return outputs


def _print_summary(
    outputs: dict[str, pd.DataFrame], min_group_cases: int, processed_dir: Path
) -> None:
    """Display concise Step 4 analysis highlights and exported CSV paths."""
    print("=== Resolution Time by Agency (hours) ===")
    print(outputs["resolution_by_agency.csv"].to_string(index=False))

    comp_df = outputs["resolution_by_complaint_type.csv"]
    top_comp = comp_df[comp_df["valid_closed_cases"] >= min_group_cases].head(15)
    print(f"\n=== Top 15 Complaint Types (valid_closed_cases >= {min_group_cases}) ===")
    print(top_comp.to_string(index=False))

    print("\n=== Weekly Volume & Open-Backlog Trend ===")
    print(outputs["weekly_trends.csv"].to_string(index=False))

    disp_df = outputs["disposition_summary.csv"]
    print("\n=== Case Disposition Breakdown ===")
    print(disp_df.to_string(index=False))
    other_row = disp_df[disp_df["disposition_category"] == "other"]
    if not other_row.empty:
        print(
            f"\n'other' bucket: {int(other_row['case_count'].iloc[0]):,} cases "
            f"({float(other_row['pct_of_total'].iloc[0]):.2f}%)"
        )

    print(f"\nSaved {len(outputs)} CSV tables to: {processed_dir}")


if __name__ == "__main__":
    run_analysis()
