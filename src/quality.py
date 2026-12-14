"""Step 3: Execute SQL data-quality checks and write reports/data_quality.md."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import sqlite3

import pandas as pd

from src.config import ProjectConfig, load_config


def parse_named_queries(sql_path: Path) -> dict[str, str]:
    """Split a SQL file with `-- @query: <name>` markers into named SQL statements."""
    queries: dict[str, str] = {}
    current_name: str | None = None
    buffer: list[str] = []

    for line in sql_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("-- @query:"):
            if current_name is not None:
                queries[current_name] = "\n".join(buffer).strip()
            current_name = stripped.split(":", 1)[1].strip()
            buffer = []
        else:
            buffer.append(line)

    if current_name is not None:
        queries[current_name] = "\n".join(buffer).strip()

    return queries


def run_quality_checks(
    db_path: Path, sql_path: Path
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run summary and agency-level quality SQL queries against SQLite."""
    queries = parse_named_queries(sql_path)
    conn = sqlite3.connect(db_path)
    try:
        summary_df = pd.read_sql_query(queries["summary"], conn)
        agency_df = pd.read_sql_query(queries["agency_breakdown"], conn)
    finally:
        conn.close()
    return summary_df, agency_df


def _df_to_markdown_table(df: pd.DataFrame) -> str:
    """Format a DataFrame as a GitHub-flavored Markdown table without extra deps."""
    headers = [str(col) for col in df.columns]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in df.itertuples(index=False, name=None):
        cells = [str(val) for val in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def write_quality_report(
    summary_df: pd.DataFrame,
    agency_df: pd.DataFrame,
    report_path: Path,
    db_path: Path,
) -> None:
    """Write the SQL quality check summary and agency breakdown to Markdown."""
    report_path.parent.mkdir(parents=True, exist_ok=True)
    total_rows = int(summary_df["total_rows"].iloc[0]) if not summary_df.empty else 0
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    lines = [
        "# NYC 311 Data Quality Report",
        "",
        f"- **Generated:** {generated_at}",
        f"- **Source database:** `{db_path.name}`",
        f"- **Total rows audited:** {total_rows:,}",
        "",
        "## Core Quality Checks",
        "",
        _df_to_markdown_table(summary_df),
        "",
        "## Agency Breakdown of Quality Issues",
        "",
        _df_to_markdown_table(agency_df),
        "",
        "## Notes",
        "",
        "- Rows with missing location or status/date mismatches are retained in `requests` so downstream analysis stays transparent.",
        "- Resolution-time analysis in Step 4 filters strictly to cases with valid `created_date`, valid `closed_date`, and `closed_date >= created_date`.",
        "",
    ]
    report_path.write_text("\n".join(lines), encoding="utf-8")


def main(cfg: ProjectConfig | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run Step 3 data-quality checks and persist the Markdown report."""
    cfg = cfg or load_config()
    sql_path = cfg.sql_dir / "quality_checks.sql"
    summary_df, agency_df = run_quality_checks(cfg.db_path, sql_path)
    write_quality_report(summary_df, agency_df, cfg.quality_report_file, cfg.db_path)

    print("=== Step 3 Data-Quality Summary ===")
    print(summary_df.to_string(index=False))
    print("\n=== Agency Breakdown ===")
    print(agency_df.to_string(index=False))
    print(f"\nSaved report to: {cfg.quality_report_file}")
    return summary_df, agency_df


if __name__ == "__main__":
    main()
