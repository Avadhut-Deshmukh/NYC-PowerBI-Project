"""Step 5 Evaluation: Compute measured precision from manual review labels."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.config import ProjectConfig, load_config

TRUTHY_LABELS = {"1", "true", "t", "yes", "y"}
FALSY_LABELS = {"0", "false", "f", "no", "n"}


def parse_binary_label(raw_value: object) -> bool | None:
    """Parse manual boolean labels ('1'/'0', 'yes'/'no', 'true'/'false'); None if blank."""
    if raw_value is None:
        return None
    text = str(raw_value).strip().lower()
    if text == "" or text == "nan":
        return None
    if text in TRUTHY_LABELS:
        return True
    if text in FALSY_LABELS:
        return False
    raise ValueError(
        f"Unrecognized is_true_duplicate value {raw_value!r}. "
        "Use 1/0, yes/no, or true/false."
    )


def evaluate_review_csv(review_path: Path) -> dict[str, float | int | None]:
    """Read human-labeled pairs from `review_path` and compute precision metrics."""
    if not review_path.exists():
        raise FileNotFoundError(
            f"Review file not found at {review_path}. Run `python -m src.duplicates` first."
        )

    df = pd.read_csv(review_path, dtype=str, keep_default_na=False)
    if "is_true_duplicate" not in df.columns:
        raise ValueError(f"Expected column 'is_true_duplicate' in {review_path}.")

    parsed = [parse_binary_label(val) for val in df["is_true_duplicate"]]
    labeled = [val for val in parsed if val is not None]

    total_rows = len(df)
    labeled_count = len(labeled)
    unlabeled_count = total_rows - labeled_count
    true_positives = sum(1 for val in labeled if val is True)
    false_positives = sum(1 for val in labeled if val is False)

    precision = round(true_positives / labeled_count, 4) if labeled_count > 0 else None

    return {
        "total_sample_rows": total_rows,
        "labeled_rows": labeled_count,
        "unlabeled_rows": unlabeled_count,
        "true_positives": true_positives,
        "false_positives": false_positives,
        "precision": precision,
    }


def main(cfg: ProjectConfig | None = None) -> dict[str, float | int | None]:
    """Print measured precision from manual review labels without fabricating metrics."""
    cfg = cfg or load_config()
    metrics = evaluate_review_csv(cfg.duplicate_review_csv)

    print("=== Duplicate Detection Precision Evaluation ===")
    print(f"Review file        : {cfg.duplicate_review_csv}")
    print(f"Total sample rows  : {metrics['total_sample_rows']}")
    print(f"Labeled rows       : {metrics['labeled_rows']}")
    print(f"Unlabeled rows     : {metrics['unlabeled_rows']}")

    if metrics["precision"] is None:
        print(
            "\nNo labels found yet in `is_true_duplicate`.\n"
            "Fill in 1/0 (or yes/no) by hand in reports/duplicate_review.csv, then re-run:\n"
            "  python -m src.evaluate"
        )
    else:
        pct = metrics["precision"] * 100.0
        print(f"True positives     : {metrics['true_positives']}")
        print(f"False positives    : {metrics['false_positives']}")
        print(f"Measured precision : {metrics['precision']:.4f} ({pct:.1f}%)")

    return metrics


if __name__ == "__main__":
    main()
