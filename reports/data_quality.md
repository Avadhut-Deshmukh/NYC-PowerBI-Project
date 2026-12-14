# NYC 311 Data Quality Report

- **Generated:** 2026-12-14 12:32 UTC
- **Source database:** `311.db`
- **Total rows audited:** 150,000

## Core Quality Checks

| check_name | description | issue_count | total_rows | pct_of_total |
| --- | --- | --- | --- | --- |
| closed_missing_closed_date | Closed status without a closed_date | 1 | 150000 | 0.001 |
| closed_before_created | closed_date earlier than created_date | 306 | 150000 | 0.204 |
| missing_location | Missing latitude or longitude | 2208 | 150000 | 1.472 |
| missing_complaint_type | Null or blank complaint_type | 0 | 150000 | 0.0 |
| exact_duplicate_rows | Excess rows identical across all columns | 0 | 150000 | 0.0 |
| non_closed_with_closed_date | Non-Closed status that already has a closed_date (status/date inconsistency) | 3644 | 150000 | 2.429 |

## Agency Breakdown of Quality Issues

| agency | total_rows | closed_missing_closed_date | closed_before_created | missing_location | non_closed_with_closed_date |
| --- | --- | --- | --- | --- | --- |
| NYPD | 59666 | 0 | 0 | 337 | 2 |
| HPD | 45067 | 0 | 185 | 1 | 0 |
| DSNY | 10970 | 1 | 0 | 286 | 0 |
| DOT | 9555 | 0 | 15 | 1272 | 177 |
| DEP | 7377 | 0 | 106 | 70 | 641 |
| DOB | 4396 | 0 | 0 | 43 | 2823 |
| DHS | 3417 | 0 | 0 | 80 | 0 |
| DPR | 3381 | 0 | 0 | 26 | 1 |
| DOHMH | 3124 | 0 | 0 | 10 | 0 |
| TLC | 1632 | 0 | 0 | 72 | 0 |
| DCWP | 986 | 0 | 0 | 11 | 0 |
| EDC | 246 | 0 | 0 | 0 | 0 |
| OOS | 168 | 0 | 0 | 0 | 0 |
| OTI | 15 | 0 | 0 | 0 | 0 |

## Notes

- Rows with missing location or status/date mismatches are retained in `requests` so downstream analysis stays transparent.
- Resolution-time analysis in Step 4 filters strictly to cases with valid `created_date`, valid `closed_date`, and `closed_date >= created_date`.
