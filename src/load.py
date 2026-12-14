"""Step 2: Load raw NYC 311 CSV into SQLite with transparent cleaning and audit logs."""

from __future__ import annotations

import logging
import re
import sqlite3
from typing import Iterable

import pandas as pd

from src.config import ProjectConfig, load_config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger(__name__)

DATE_COLUMNS = (
    "created_date",
    "closed_date",
    "resolution_action_updated_date",
    "due_date",
)


def normalize_column_name(name: str) -> str:
    """Convert any raw CSV header into lowercase snake_case."""
    cleaned = re.sub(r"[^0-9a-zA-Z]+", "_", name.strip().lower())
    return cleaned.strip("_")


def parse_timestamp_series(series: pd.Series) -> tuple[pd.Series, dict[str, int]]:
    """Parse date/timestamp strings to SQLite-friendly 'YYYY-MM-DD HH:MM:SS' text.

    Using ISO-8601 strings without the 'T' separator lets SQLite functions such as
    julianday() and strftime() operate directly without extra string slicing.
    """
    as_text = series.astype("string").str.strip()
    non_empty_mask = as_text.notna() & (as_text != "")
    non_empty_count = int(non_empty_mask.sum())

    parsed = pd.to_datetime(as_text.where(non_empty_mask), format="mixed", errors="coerce")
    parsed_count = int(parsed.notna().sum())
    failed_count = non_empty_count - parsed_count

    formatted = parsed.dt.strftime("%Y-%m-%d %H:%M:%S")
    # Store missing/failed timestamps as SQL NULL (None) rather than literal 'NaT'.
    formatted = formatted.where(parsed.notna(), other=None)

    stats = {
        "non_empty": non_empty_count,
        "parsed": parsed_count,
        "failed": failed_count,
    }
    return formatted, stats


def round_coordinate_series(
    series: pd.Series, decimals: int
) -> tuple[pd.Series, dict[str, int]]:
    """Convert coordinates to float and round to `decimals`, tracking modified rows."""
    as_text = series.astype("string").str.strip()
    non_empty_mask = as_text.notna() & (as_text != "")
    non_empty_count = int(non_empty_mask.sum())
    missing_count = int(len(series) - non_empty_count)

    numeric = pd.to_numeric(as_text.where(non_empty_mask), errors="coerce")
    valid_count = int(numeric.notna().sum())
    invalid_numeric = non_empty_count - valid_count

    rounded = numeric.round(decimals)
    # Count only values whose representation actually changed due to rounding.
    changed_count = int((rounded.notna() & (rounded != numeric)).sum())

    stats = {
        "valid": valid_count,
        "missing_empty": missing_count,
        "invalid_numeric": invalid_numeric,
        "changed_by_rounding": changed_count,
    }
    return rounded, stats


def clean_chunk(
    chunk: pd.DataFrame,
    coord_decimals: int,
    date_columns: Iterable[str] = DATE_COLUMNS,
) -> tuple[pd.DataFrame, dict]:
    """Normalize headers, trim text, parse dates, and round lat/lon for one chunk.

    Rows with quality issues (missing complaint_type, missing location, invalid closed_date)
    are intentionally preserved so Step 3's SQL quality checks can measure them accurately.
    Only rows missing a usable `unique_key` are excluded and logged.
    """
    df = chunk.copy()
    raw_columns = list(df.columns)
    df.columns = [normalize_column_name(c) for c in raw_columns]

    # Trim surrounding whitespace on text columns while preserving missing values as NULL.
    text_trimmed = 0
    for col in df.columns:
        if col in date_columns or col in ("latitude", "longitude"):
            continue
        if pd.api.types.is_string_dtype(df[col]) or df[col].dtype == object:
            before = df[col].astype("string")
            after = before.str.strip()
            changed = int(((before.notna()) & (before != after)).sum())
            text_trimmed += changed
            # Convert empty strings to None so SQLite stores true NULLs.
            df[col] = after.where(after != "", other=None)

    date_stats: dict[str, dict[str, int]] = {}
    for col in date_columns:
        if col in df.columns:
            df[col], date_stats[col] = parse_timestamp_series(df[col])

    coord_stats: dict[str, dict[str, int]] = {}
    for col in ("latitude", "longitude"):
        if col in df.columns:
            df[col], coord_stats[col] = round_coordinate_series(df[col], coord_decimals)

    rows_read = len(df)
    excluded_missing_key = 0
    if "unique_key" in df.columns:
        valid_key_mask = df["unique_key"].notna() & (df["unique_key"].astype(str).str.strip() != "")
        excluded_missing_key = int((~valid_key_mask).sum())
        if excluded_missing_key > 0:
            df = df.loc[valid_key_mask].copy()

    chunk_log = {
        "raw_columns": raw_columns,
        "normalized_columns": list(df.columns),
        "rows_read": rows_read,
        "rows_kept": len(df),
        "excluded_missing_key": excluded_missing_key,
        "text_values_trimmed": text_trimmed,
        "date_stats": date_stats,
        "coord_stats": coord_stats,
    }
    return df, chunk_log


def create_indexes(conn: sqlite3.Connection, columns: list[str]) -> None:
    """Create B-tree indexes on columns used by quality, analysis, and duplicate queries."""
    index_specs = [
        ("idx_requests_unique_key", ["unique_key"]),
        ("idx_requests_created_date", ["created_date"]),
        ("idx_requests_closed_date", ["closed_date"]),
        ("idx_requests_agency", ["agency"]),
        ("idx_requests_complaint_type", ["complaint_type"]),
        ("idx_requests_status", ["status"]),
        ("idx_requests_lat_lon", ["latitude", "longitude"]),
    ]
    for idx_name, cols in index_specs:
        if all(c in columns for c in cols):
            col_sql = ", ".join(cols)
            conn.execute(f"CREATE INDEX IF NOT EXISTS {idx_name} ON requests ({col_sql});")
    conn.commit()


def load_csv_to_sqlite(cfg: ProjectConfig) -> dict:
    """Stream the raw 311 CSV into SQLite table `requests` and log all changes."""
    if not cfg.raw_csv.exists():
        raise FileNotFoundError(
            f"Raw CSV not found at {cfg.raw_csv}. Download NYC 311 data before running load.py."
        )

    cfg.db_path.parent.mkdir(parents=True, exist_ok=True)
    if cfg.db_path.exists():
        cfg.db_path.unlink()

    totals = {
        "rows_read": 0,
        "rows_loaded": 0,
        "excluded_missing_key": 0,
        "text_values_trimmed": 0,
        "date_stats": {},
        "coord_stats": {},
        "normalized_columns": [],
    }

    logger.info("Loading %s into %s (chunk_size=%d)...", cfg.raw_csv, cfg.db_path, cfg.chunk_size)

    conn = sqlite3.connect(cfg.db_path)
    try:
        reader = pd.read_csv(
            cfg.raw_csv,
            dtype=str,
            keep_default_na=False,
            chunksize=cfg.chunk_size,
        )
        for chunk_idx, raw_chunk in enumerate(reader):
            cleaned, log = clean_chunk(raw_chunk, coord_decimals=cfg.coord_decimals)
            if chunk_idx == 0:
                totals["normalized_columns"] = log["normalized_columns"]

            cleaned.to_sql(
                "requests",
                conn,
                if_exists="replace" if chunk_idx == 0 else "append",
                index=False,
            )

            totals["rows_read"] += log["rows_read"]
            totals["rows_loaded"] += log["rows_kept"]
            totals["excluded_missing_key"] += log["excluded_missing_key"]
            totals["text_values_trimmed"] += log["text_values_trimmed"]

            for col, stats in log["date_stats"].items():
                agg = totals["date_stats"].setdefault(
                    col, {"non_empty": 0, "parsed": 0, "failed": 0}
                )
                for k, v in stats.items():
                    agg[k] += v

            for col, stats in log["coord_stats"].items():
                agg = totals["coord_stats"].setdefault(
                    col,
                    {"valid": 0, "missing_empty": 0, "invalid_numeric": 0, "changed_by_rounding": 0},
                )
                for k, v in stats.items():
                    agg[k] += v

        create_indexes(conn, totals["normalized_columns"])

        # Check how many duplicate unique_key rows exist (not dropped, flagged for Step 3).
        dup_key_rows = conn.execute(
            """
            SELECT COALESCE(SUM(cnt - 1), 0)
            FROM (
                SELECT unique_key, COUNT(*) AS cnt
                FROM requests
                GROUP BY unique_key
                HAVING cnt > 1
            );
            """
        ).fetchone()[0]
        totals["duplicate_unique_key_excess_rows"] = int(dup_key_rows)
    finally:
        conn.close()

    _log_summary(totals, cfg.coord_decimals)
    return totals


def _log_summary(totals: dict, coord_decimals: int) -> None:
    """Print an auditable summary of rows loaded, modified, and excluded."""
    logger.info("=== Step 2 Load & Clean Summary ===")
    logger.info("Total CSV rows read          : %d", totals["rows_read"])
    logger.info("Total rows loaded to SQLite  : %d", totals["rows_loaded"])
    logger.info(
        "Rows excluded (missing key)  : %d", totals["excluded_missing_key"]
    )
    logger.info("Text values trimmed          : %d", totals["text_values_trimmed"])
    logger.info(
        "Duplicate unique_key rows    : %d (kept for Step 3 quality audit)",
        totals["duplicate_unique_key_excess_rows"],
    )
    for col, stats in totals["date_stats"].items():
        logger.info(
            "Date %-30s -> non_empty=%d, parsed=%d, unparseable_to_null=%d",
            col,
            stats["non_empty"],
            stats["parsed"],
            stats["failed"],
        )
    for col, stats in totals["coord_stats"].items():
        logger.info(
            "Coord %-10s (round=%d) -> valid=%d, missing_empty=%d, invalid_to_null=%d, rounded=%d",
            col,
            coord_decimals,
            stats["valid"],
            stats["missing_empty"],
            stats["invalid_numeric"],
            stats["changed_by_rounding"],
        )


if __name__ == "__main__":
    config = load_config()
    load_csv_to_sqlite(config)
