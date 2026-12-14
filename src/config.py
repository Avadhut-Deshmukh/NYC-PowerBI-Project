"""Centralized configuration loader using Python 3.11+ built-in tomllib."""

from dataclasses import dataclass
from pathlib import Path
import tomllib


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.toml"


@dataclass(frozen=True)
class ProjectConfig:
    """Typed container for all project paths and analysis thresholds."""

    raw_csv: Path
    db_path: Path
    processed_dir: Path
    reports_dir: Path
    sql_dir: Path
    coord_decimals: int
    chunk_size: int
    quality_report_file: Path
    quantiles: tuple[float, ...]
    min_group_cases: int
    time_window_hours: float
    max_distance_meters: float
    sensitivity_grid: tuple[tuple[float, float], ...]
    eval_sample_size: int
    random_seed: int
    duplicate_review_csv: Path
    duplicate_pairs_csv: Path


def _resolve_path(raw_path: str, root: Path) -> Path:
    """Resolve a relative config path against the project root."""
    path = Path(raw_path)
    return path if path.is_absolute() else root / path


def load_config(config_path: Path = DEFAULT_CONFIG_PATH) -> ProjectConfig:
    """Load and validate project settings from a TOML configuration file."""
    with config_path.open("rb") as f:
        data = tomllib.load(f)

    root = config_path.resolve().parent
    paths = data["paths"]
    ingest = data["ingest"]
    quality = data["quality"]
    analysis = data["analysis"]
    duplicates = data["duplicates"]

    return ProjectConfig(
        raw_csv=_resolve_path(paths["raw_csv"], root),
        db_path=_resolve_path(paths["db_path"], root),
        processed_dir=_resolve_path(paths["processed_dir"], root),
        reports_dir=_resolve_path(paths["reports_dir"], root),
        sql_dir=_resolve_path(paths["sql_dir"], root),
        coord_decimals=int(ingest["coord_decimals"]),
        chunk_size=int(ingest["chunk_size"]),
        quality_report_file=_resolve_path(quality["report_file"], root),
        quantiles=tuple(float(q) for q in analysis["quantiles"]),
        min_group_cases=int(analysis["min_group_cases"]),
        time_window_hours=float(duplicates["time_window_hours"]),
        max_distance_meters=float(duplicates["max_distance_meters"]),
        sensitivity_grid=tuple(
            (float(pair[0]), float(pair[1])) for pair in duplicates["sensitivity_grid"]
        ),
        eval_sample_size=int(duplicates["eval_sample_size"]),
        random_seed=int(duplicates["random_seed"]),
        duplicate_review_csv=_resolve_path(duplicates["review_csv"], root),
        duplicate_pairs_csv=_resolve_path(duplicates["pairs_csv"], root),
    )


if __name__ == "__main__":
    cfg = load_config()
    print("Loaded configuration from:", DEFAULT_CONFIG_PATH)
    print(f"  raw_csv             : {cfg.raw_csv}")
    print(f"  db_path             : {cfg.db_path}")
    print(f"  coord_decimals      : {cfg.coord_decimals}")
    print(f"  time_window_hours   : {cfg.time_window_hours}")
    print(f"  max_distance_meters : {cfg.max_distance_meters}")
    print(f"  sensitivity_grid    : {cfg.sensitivity_grid}")
    print(f"  eval_sample_size    : {cfg.eval_sample_size}")
