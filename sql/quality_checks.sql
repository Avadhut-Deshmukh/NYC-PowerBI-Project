-- Step 3: SQL Data-Quality Checks for NYC 311 `requests` table.
-- Queries are tagged with `-- @query: <name>` so src/quality.py can execute them directly.

-- @query: summary
WITH base AS (
    SELECT COUNT(*) AS total_rows
    FROM requests
),
exact_dups AS (
    SELECT COALESCE(SUM(cnt - 1), 0) AS dup_count
    FROM (
        SELECT COUNT(*) AS cnt
        FROM requests
        GROUP BY
            unique_key,
            created_date,
            closed_date,
            agency,
            agency_name,
            complaint_type,
            descriptor,
            location_type,
            incident_zip,
            incident_address,
            street_name,
            borough,
            status,
            resolution_description,
            resolution_action_updated_date,
            latitude,
            longitude
        HAVING COUNT(*) > 1
    )
),
checks AS (
    SELECT
        1 AS sort_order,
        'closed_missing_closed_date' AS check_name,
        'Closed status without a closed_date' AS description,
        SUM(
            CASE
                WHEN LOWER(COALESCE(status, '')) = 'closed'
                 AND (closed_date IS NULL OR TRIM(closed_date) = '')
                THEN 1 ELSE 0
            END
        ) AS issue_count
    FROM requests

    UNION ALL

    SELECT
        2 AS sort_order,
        'closed_before_created' AS check_name,
        'closed_date earlier than created_date' AS description,
        SUM(
            CASE
                WHEN created_date IS NOT NULL
                 AND closed_date IS NOT NULL
                 AND julianday(closed_date) < julianday(created_date)
                THEN 1 ELSE 0
            END
        ) AS issue_count
    FROM requests

    UNION ALL

    SELECT
        3 AS sort_order,
        'missing_location' AS check_name,
        'Missing latitude or longitude' AS description,
        SUM(
            CASE
                WHEN latitude IS NULL OR longitude IS NULL
                THEN 1 ELSE 0
            END
        ) AS issue_count
    FROM requests

    UNION ALL

    SELECT
        4 AS sort_order,
        'missing_complaint_type' AS check_name,
        'Null or blank complaint_type' AS description,
        SUM(
            CASE
                WHEN complaint_type IS NULL OR TRIM(complaint_type) = ''
                THEN 1 ELSE 0
            END
        ) AS issue_count
    FROM requests

    UNION ALL

    SELECT
        5 AS sort_order,
        'exact_duplicate_rows' AS check_name,
        'Excess rows identical across all columns' AS description,
        dup_count AS issue_count
    FROM exact_dups

    UNION ALL

    SELECT
        6 AS sort_order,
        'non_closed_with_closed_date' AS check_name,
        'Non-Closed status that already has a closed_date (status/date inconsistency)' AS description,
        SUM(
            CASE
                WHEN LOWER(COALESCE(status, '')) != 'closed'
                 AND closed_date IS NOT NULL
                THEN 1 ELSE 0
            END
        ) AS issue_count
    FROM requests
)
SELECT
    c.check_name,
    c.description,
    COALESCE(c.issue_count, 0) AS issue_count,
    b.total_rows,
    ROUND(COALESCE(c.issue_count, 0) * 100.0 / NULLIF(b.total_rows, 0), 3) AS pct_of_total
FROM checks c
CROSS JOIN base b
ORDER BY c.sort_order;

-- @query: agency_breakdown
SELECT
    COALESCE(agency, 'UNKNOWN') AS agency,
    COUNT(*) AS total_rows,
    SUM(
        CASE
            WHEN LOWER(COALESCE(status, '')) = 'closed' AND closed_date IS NULL
            THEN 1 ELSE 0
        END
    ) AS closed_missing_closed_date,
    SUM(
        CASE
            WHEN created_date IS NOT NULL
             AND closed_date IS NOT NULL
             AND julianday(closed_date) < julianday(created_date)
            THEN 1 ELSE 0
        END
    ) AS closed_before_created,
    SUM(
        CASE
            WHEN latitude IS NULL OR longitude IS NULL
            THEN 1 ELSE 0
        END
    ) AS missing_location,
    SUM(
        CASE
            WHEN LOWER(COALESCE(status, '')) != 'closed' AND closed_date IS NOT NULL
            THEN 1 ELSE 0
        END
    ) AS non_closed_with_closed_date
FROM requests
GROUP BY COALESCE(agency, 'UNKNOWN')
ORDER BY total_rows DESC;
