"""Step 5: Rule-based duplicate detection, sensitivity analysis, and review sampling."""

from __future__ import annotations

import argparse
import math
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import ProjectConfig, load_config

EARTH_RADIUS_METERS = 6_371_000.0


def haversine_meters_vec(
    lat1_rad: float,
    lon1_rad: float,
    lat2_rad: np.ndarray,
    lon2_rad: np.ndarray,
) -> np.ndarray:
    """Compute vectorized Haversine distance in meters from one point to an array."""
    dlat = lat2_rad - lat1_rad
    dlon = lon2_rad - lon1_rad
    a = np.sin(dlat / 2.0) ** 2 + math.cos(lat1_rad) * np.cos(lat2_rad) * np.sin(dlon / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_METERS * np.arcsin(np.minimum(1.0, np.sqrt(a)))


class UnionFind:
    """Minimal Disjoint-Set structure to assign connected duplicate-group IDs."""

    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        """Find component root with path compression."""
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        """Merge two indices into the same duplicate component."""
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            if ra < rb:
                self.parent[rb] = ra
            else:
                self.parent[ra] = rb


def load_candidate_requests(db_path: Path) -> tuple[pd.DataFrame, int]:
    """Load requests that have valid complaint_type, created_date, and coordinates."""
    conn = sqlite3.connect(db_path)
    try:
        total_rows = int(conn.execute("SELECT COUNT(*) FROM requests").fetchone()[0])
        df = pd.read_sql_query(
            """
            SELECT
                unique_key,
                agency,
                TRIM(complaint_type) AS complaint_type,
                descriptor,
                created_date,
                incident_address,
                borough,
                resolution_description,
                latitude,
                longitude
            FROM requests
            WHERE complaint_type IS NOT NULL
              AND TRIM(complaint_type) != ''
              AND created_date IS NOT NULL
              AND latitude IS NOT NULL
              AND longitude IS NOT NULL
            """,
            conn,
        )
    finally:
        conn.close()

    return df, total_rows


def detect_duplicate_pairs(
    requests_df: pd.DataFrame,
    time_window_hours: float,
    max_distance_meters: float,
) -> pd.DataFrame:
    """Flag pairs sharing complaint_type within time and distance thresholds.

    Uses a time-sorted sliding window per complaint_type so runtime stays near-linear
    for 100k-200k rows instead of O(N^2), while checking exact Haversine distance.
    """
    required_cols = {"unique_key", "complaint_type", "created_date", "latitude", "longitude"}
    missing = required_cols - set(requests_df.columns)
    if missing:
        raise ValueError(f"Missing required columns for duplicate detection: {sorted(missing)}")

    work = requests_df.copy()
    work["complaint_type"] = work["complaint_type"].astype("string").str.strip()
    work["_ts"] = pd.to_datetime(work["created_date"], format="mixed", errors="coerce")
    work["_lat"] = pd.to_numeric(work["latitude"], errors="coerce")
    work["_lon"] = pd.to_numeric(work["longitude"], errors="coerce")

    work = work.dropna(subset=["unique_key", "complaint_type", "_ts", "_lat", "_lon"])
    work = work[work["complaint_type"] != ""].copy()

    empty_columns = [
        "duplicate_group_id",
        "unique_key_1",
        "unique_key_2",
        "agency",
        "complaint_type",
        "descriptor_1",
        "descriptor_2",
        "created_date_1",
        "created_date_2",
        "time_diff_hours",
        "distance_meters",
        "incident_address_1",
        "incident_address_2",
        "borough",
        "latitude_1",
        "longitude_1",
        "latitude_2",
        "longitude_2",
    ]
    if work.empty:
        return pd.DataFrame(columns=empty_columns)

    # Sort deterministically by complaint_type, timestamp, then unique_key.
    work = work.sort_values(["complaint_type", "_ts", "unique_key"]).reset_index(drop=True)
    # Use total_seconds() instead of raw int64 cast so pandas 3.x [us]/[ns] dtypes behave identically.
    work["_epoch_sec"] = (work["_ts"] - pd.Timestamp("1970-01-01")).dt.total_seconds()
    work["_lat_rad"] = np.radians(work["_lat"].to_numpy())
    work["_lon_rad"] = np.radians(work["_lon"].to_numpy())

    window_sec = time_window_hours * 3600.0
    lat_tol_deg = max_distance_meters / 110_574.0 + 1e-6
    pair_indices: list[tuple[int, int, float, float]] = []

    epochs = work["_epoch_sec"].to_numpy()
    lats = work["_lat"].to_numpy()
    lons = work["_lon"].to_numpy()
    lat_rads = work["_lat_rad"].to_numpy()
    lon_rads = work["_lon_rad"].to_numpy()

    # Process each complaint_type slice independently using a sliding right pointer.
    group_bounds = work.groupby("complaint_type", sort=False).indices
    for _, idx_arr in group_bounds.items():
        n_grp = len(idx_arr)
        if n_grp < 2:
            continue

        start = int(idx_arr[0])
        end = int(idx_arr[-1]) + 1
        right = start + 1

        for i in range(start, end - 1):
            if right <= i:
                right = i + 1
            limit_t = epochs[i] + window_sec
            while right < end and epochs[right] <= limit_t:
                right += 1

            if right <= i + 1:
                continue

            # Cheap bounding-box filter avoids running trig functions on distant city pairs.
            cos_lat = max(0.1, abs(math.cos(float(lat_rads[i]))))
            lon_tol_deg = max_distance_meters / (111_320.0 * cos_lat) + 1e-6
            box_mask = (
                (np.abs(lats[i + 1 : right] - lats[i]) <= lat_tol_deg)
                & (np.abs(lons[i + 1 : right] - lons[i]) <= lon_tol_deg)
            )
            box_offsets = np.flatnonzero(box_mask)
            if len(box_offsets) == 0:
                continue

            cand_idx = (i + 1) + box_offsets
            dists = haversine_meters_vec(
                float(lat_rads[i]),
                float(lon_rads[i]),
                lat_rads[cand_idx],
                lon_rads[cand_idx],
            )
            match_pos = np.flatnonzero(dists <= max_distance_meters)
            for pos in match_pos:
                j = int(cand_idx[pos])
                dt_hours = round((epochs[j] - epochs[i]) / 3600.0, 3)
                dist_m = round(float(dists[pos]), 1)
                pair_indices.append((i, j, dt_hours, dist_m))

    if not pair_indices:
        return pd.DataFrame(columns=empty_columns)

    # Build connected components across flagged pairs so transitive clusters share a group ID.
    uf = UnionFind(len(work))
    for i, j, _, _ in pair_indices:
        uf.union(i, j)

    root_to_group_id: dict[int, str] = {}
    next_id = 1
    group_ids: list[str] = []
    i_idx = np.empty(len(pair_indices), dtype=np.int64)
    j_idx = np.empty(len(pair_indices), dtype=np.int64)
    dt_vals = np.empty(len(pair_indices), dtype=np.float64)
    dist_vals = np.empty(len(pair_indices), dtype=np.float64)

    for k, (i, j, dt_hours, dist_m) in enumerate(pair_indices):
        root = uf.find(i)
        if root not in root_to_group_id:
            root_to_group_id[root] = f"DUP-{next_id:05d}"
            next_id += 1
        group_ids.append(root_to_group_id[root])
        i_idx[k] = i
        j_idx[k] = j
        dt_vals[k] = dt_hours
        dist_vals[k] = dist_m

    def _col_slice(col: str, idx: np.ndarray) -> np.ndarray | list[None]:
        if col in work.columns:
            return work[col].to_numpy()[idx]
        return [None] * len(idx)

    # Assemble DataFrame via vectorized array indexing (avoids millions of slow .at[] calls).
    return pd.DataFrame(
        {
            "duplicate_group_id": group_ids,
            "unique_key_1": work["unique_key"].to_numpy()[i_idx],
            "unique_key_2": work["unique_key"].to_numpy()[j_idx],
            "agency": _col_slice("agency", i_idx),
            "complaint_type": work["complaint_type"].to_numpy()[i_idx],
            "descriptor_1": _col_slice("descriptor", i_idx),
            "descriptor_2": _col_slice("descriptor", j_idx),
            "created_date_1": work["created_date"].to_numpy()[i_idx],
            "created_date_2": work["created_date"].to_numpy()[j_idx],
            "time_diff_hours": dt_vals,
            "distance_meters": dist_vals,
            "incident_address_1": _col_slice("incident_address", i_idx),
            "incident_address_2": _col_slice("incident_address", j_idx),
            "borough": _col_slice("borough", i_idx),
            "latitude_1": lats[i_idx],
            "longitude_1": lons[i_idx],
            "latitude_2": lats[j_idx],
            "longitude_2": lons[j_idx],
        },
        columns=empty_columns,
    )


def run_sensitivity_analysis(
    requests_df: pd.DataFrame,
    grid: tuple[tuple[float, float], ...],
    total_valid_requests: int,
    precomputed: dict[tuple[float, float], pd.DataFrame] | None = None,
) -> pd.DataFrame:
    """Compare duplicate flag counts across multiple (time_window, distance) settings."""
    precomputed = precomputed or {}
    rows = []
    for hours, meters in grid:
        key = (float(hours), float(meters))
        pairs_df = precomputed.get(key)
        if pairs_df is None:
            pairs_df = detect_duplicate_pairs(
                requests_df,
                time_window_hours=hours,
                max_distance_meters=meters,
            )
        unique_keys = (
            set(pairs_df["unique_key_1"]).union(set(pairs_df["unique_key_2"]))
            if not pairs_df.empty
            else set()
        )
        pct_reqs = (
            round(len(unique_keys) * 100.0 / total_valid_requests, 2)
            if total_valid_requests
            else 0.0
        )
        rows.append(
            {
                "time_window_hours": hours,
                "max_distance_meters": meters,
                "flagged_pairs": len(pairs_df),
                "duplicate_groups": int(pairs_df["duplicate_group_id"].nunique())
                if not pairs_df.empty
                else 0,
                "unique_requests_flagged": len(unique_keys),
                "pct_of_geocoded_requests": pct_reqs,
            }
        )
    return pd.DataFrame(rows)


def export_review_sample(
    pairs_df: pd.DataFrame,
    review_path: Path,
    sample_size: int,
    random_seed: int,
    overwrite: bool = False,
) -> bool:
    """Export a random sample of flagged pairs with an empty `is_true_duplicate` column.

    Refuses to overwrite an already-labeled review file unless `overwrite=True` so
    manual human labels are never accidentally lost.
    """
    review_path.parent.mkdir(parents=True, exist_ok=True)
    if review_path.exists() and not overwrite:
        existing = pd.read_csv(review_path, dtype=str, keep_default_na=False)
        if "is_true_duplicate" in existing.columns:
            has_labels = (existing["is_true_duplicate"].str.strip() != "").any()
            if has_labels:
                print(
                    f"Preserving existing labeled review file at {review_path} "
                    "(pass --overwrite-review to regenerate)."
                )
                return False

    n = min(sample_size, len(pairs_df))
    sample_df = pairs_df.sample(n=n, random_state=random_seed).copy() if n > 0 else pairs_df.copy()
    review_cols = [
        "duplicate_group_id",
        "unique_key_1",
        "unique_key_2",
        "agency",
        "complaint_type",
        "descriptor_1",
        "descriptor_2",
        "created_date_1",
        "created_date_2",
        "time_diff_hours",
        "distance_meters",
        "incident_address_1",
        "incident_address_2",
        "borough",
    ]
    sample_df = sample_df[[c for c in review_cols if c in sample_df.columns]].copy()
    sample_df["is_true_duplicate"] = ""
    sample_df.to_csv(review_path, index=False)
    return True


def main(cfg: ProjectConfig | None = None, overwrite_review: bool = False) -> None:
    """Run default duplicate detection, sensitivity table, and manual review export."""
    cfg = cfg or load_config()
    cfg.processed_dir.mkdir(parents=True, exist_ok=True)

    requests_df, total_rows = load_candidate_requests(cfg.db_path)
    excluded = total_rows - len(requests_df)
    print(
        f"Loaded {len(requests_df):,} geocoded requests for duplicate detection "
        f"(excluded {excluded:,} rows missing coordinates/type/created_date)."
    )

    pairs_df = detect_duplicate_pairs(
        requests_df,
        time_window_hours=cfg.time_window_hours,
        max_distance_meters=cfg.max_distance_meters,
    )
    pairs_df.to_csv(cfg.duplicate_pairs_csv, index=False)

    sensitivity_df = run_sensitivity_analysis(
        requests_df,
        grid=cfg.sensitivity_grid,
        total_valid_requests=len(requests_df),
        precomputed={(cfg.time_window_hours, cfg.max_distance_meters): pairs_df},
    )
    sensitivity_path = cfg.processed_dir / "duplicate_sensitivity.csv"
    sensitivity_df.to_csv(sensitivity_path, index=False)

    # Persist pairs and sensitivity results into SQLite for the Streamlit dashboard.
    conn = sqlite3.connect(cfg.db_path)
    try:
        pairs_df.to_sql("duplicate_pairs", conn, if_exists="replace", index=False)
        sensitivity_df.to_sql("duplicate_sensitivity", conn, if_exists="replace", index=False)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_dup_group ON duplicate_pairs (duplicate_group_id);"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_dup_agency ON duplicate_pairs (agency);"
        )
        conn.commit()
    finally:
        conn.close()

    wrote_review = export_review_sample(
        pairs_df,
        review_path=cfg.duplicate_review_csv,
        sample_size=cfg.eval_sample_size,
        random_seed=cfg.random_seed,
        overwrite=overwrite_review,
    )

    print(
        f"\n=== Default Rule (<= {cfg.time_window_hours}h, <= {cfg.max_distance_meters}m) ==="
    )
    print(f"Flagged pairs    : {len(pairs_df):,}")
    print(
        f"Duplicate groups : {pairs_df['duplicate_group_id'].nunique() if not pairs_df.empty else 0:,}"
    )
    print(f"Saved pairs CSV  : {cfg.duplicate_pairs_csv}")
    if wrote_review:
        print(f"Saved review CSV : {cfg.duplicate_review_csv} ({min(cfg.eval_sample_size, len(pairs_df))} rows, empty labels)")

    print("\n=== Sensitivity Comparison ===")
    print(sensitivity_df.to_string(index=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="NYC 311 Rule-Based Duplicate Detection")
    parser.add_argument(
        "--overwrite-review",
        action="store_true",
        help="Regenerate reports/duplicate_review.csv even if labels already exist.",
    )
    args = parser.parse_args()
    main(overwrite_review=args.overwrite_review)
