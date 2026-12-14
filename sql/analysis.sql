-- Step 4: SQL Analytical Queries for NYC 311 `requests` table.
-- Queries are tagged with `-- @query: <name>` for execution by src/analysis.py.

-- @query: valid_closed_cases
-- Filter out rows with missing timestamps or negative duration (closed_date < created_date)
-- identified in Step 3 so resolution time distributions are not corrupted.
SELECT
    unique_key,
    COALESCE(agency, 'UNKNOWN') AS agency,
    COALESCE(complaint_type, 'UNKNOWN') AS complaint_type,
    created_date,
    closed_date,
    ROUND((julianday(closed_date) - julianday(created_date)) * 24.0, 4) AS resolution_hours
FROM requests
WHERE created_date IS NOT NULL
  AND closed_date IS NOT NULL
  AND julianday(closed_date) >= julianday(created_date);

-- @query: agency_volume_backlog
SELECT
    COALESCE(agency, 'UNKNOWN') AS agency,
    COUNT(*) AS total_requests,
    SUM(
        CASE
            WHEN LOWER(COALESCE(status, '')) != 'closed' AND closed_date IS NULL
            THEN 1 ELSE 0
        END
    ) AS current_open_backlog
FROM requests
GROUP BY COALESCE(agency, 'UNKNOWN')
ORDER BY total_requests DESC;

-- @query: complaint_volume_backlog
SELECT
    COALESCE(agency, 'UNKNOWN') AS agency,
    COALESCE(complaint_type, 'UNKNOWN') AS complaint_type,
    COUNT(*) AS total_requests,
    SUM(
        CASE
            WHEN LOWER(COALESCE(status, '')) != 'closed' AND closed_date IS NULL
            THEN 1 ELSE 0
        END
    ) AS current_open_backlog
FROM requests
GROUP BY COALESCE(agency, 'UNKNOWN'), COALESCE(complaint_type, 'UNKNOWN')
ORDER BY total_requests DESC;

-- @query: weekly_trends
-- Weekly volume (Monday-start ISO-style week) + point-in-time open backlog at week end.
WITH weeks AS (
    SELECT DISTINCT
        date(created_date, 'weekday 0', '-6 days') AS week_start,
        date(created_date, 'weekday 0') || ' 23:59:59' AS week_end
    FROM requests
    WHERE created_date IS NOT NULL
)
SELECT
    w.week_start,
    date(w.week_start, '+6 days') AS week_end_date,
    (
        SELECT COUNT(*)
        FROM requests r
        WHERE date(r.created_date, 'weekday 0', '-6 days') = w.week_start
    ) AS created_count,
    (
        SELECT COUNT(*)
        FROM requests r
        WHERE r.closed_date IS NOT NULL
          AND date(r.closed_date, 'weekday 0', '-6 days') = w.week_start
          AND julianday(r.closed_date) >= julianday(r.created_date)
    ) AS closed_count,
    (
        SELECT COUNT(*)
        FROM requests r
        WHERE r.created_date <= w.week_end
          AND (
              (r.closed_date IS NULL AND LOWER(COALESCE(r.status, '')) != 'closed')
              OR r.closed_date > w.week_end
          )
    ) AS open_backlog_end_of_week
FROM weeks w
ORDER BY w.week_start;

-- @query: daily_trends
-- Daily granularity alongside weekly_trends for short-window dashboards.
WITH days AS (
    SELECT DISTINCT date(created_date) AS day_date
    FROM requests
    WHERE created_date IS NOT NULL
)
SELECT
    d.day_date,
    (
        SELECT COUNT(*)
        FROM requests r
        WHERE date(r.created_date) = d.day_date
    ) AS created_count,
    (
        SELECT COUNT(*)
        FROM requests r
        WHERE r.closed_date IS NOT NULL
          AND date(r.closed_date) = d.day_date
          AND julianday(r.closed_date) >= julianday(r.created_date)
    ) AS closed_count,
    (
        SELECT COUNT(*)
        FROM requests r
        WHERE r.created_date <= (d.day_date || ' 23:59:59')
          AND (
              (r.closed_date IS NULL AND LOWER(COALESCE(r.status, '')) != 'closed')
              OR r.closed_date > (d.day_date || ' 23:59:59')
          )
    ) AS open_backlog_end_of_day
FROM days d
ORDER BY d.day_date;

-- @query: disposition_by_agency
-- Transparent, ordered keyword rules mapping free-text resolution_description
-- into 7 operational categories + 'other'. Negated violation phrases are checked
-- BEFORE positive violation keywords to prevent false matches.
WITH classified AS (
    SELECT
        COALESCE(agency, 'UNKNOWN') AS agency,
        CASE
            WHEN resolution_description IS NULL
              OR TRIM(resolution_description) = ''
              OR LOWER(TRIM(resolution_description)) = 'n/a'
              OR LOWER(resolution_description) LIKE '%has been submitted to%'
              OR LOWER(resolution_description) LIKE '%has received your complaint%'
              OR LOWER(resolution_description) LIKE '%check back later%'
              OR LOWER(resolution_description) LIKE '%reviewed the condition you reported%'
              OR LOWER(resolution_description) LIKE '%service request status for this request is available%'
              OR LOWER(resolution_description) LIKE '%still open%'
            THEN 'pending_or_in_review'

            WHEN LOWER(resolution_description) LIKE '%duplicate%'
              OR LOWER(resolution_description) LIKE '%previously filed%'
              OR LOWER(resolution_description) LIKE '%does not fall under the jurisdiction%'
              OR LOWER(resolution_description) LIKE '%transferred%'
            THEN 'duplicate_or_out_of_jurisdiction'

            WHEN LOWER(resolution_description) LIKE '%no criminal violation%'
              OR LOWER(resolution_description) LIKE '%no evidence of a criminal violation%'
              OR LOWER(resolution_description) LIKE '%no violation%'
              OR LOWER(resolution_description) LIKE '%no violations%'
              OR LOWER(resolution_description) LIKE '%didn''t issue a violation%'
              OR LOWER(resolution_description) LIKE '%did not violate%'
              OR LOWER(resolution_description) LIKE '%no condition%'
              OR LOWER(resolution_description) LIKE '%action was not necessary%'
              OR LOWER(resolution_description) LIKE '%no further action%'
              OR LOWER(resolution_description) LIKE '%had been restored%'
              OR LOWER(resolution_description) LIKE '%corrected without%'
            THEN 'no_violation_or_condition_resolved'

            WHEN LOWER(resolution_description) LIKE '%unable to gain entry%'
              OR LOWER(resolution_description) LIKE '%couldn''t enter%'
              OR LOWER(resolution_description) LIKE '%couldn''t get access%'
              OR LOWER(resolution_description) LIKE '%couldn''t confirm%'
              OR LOWER(resolution_description) LIKE '%could not confirm%'
              OR LOWER(resolution_description) LIKE '%cancelled the inspection%'
              OR LOWER(resolution_description) LIKE '%could not find%'
              OR LOWER(resolution_description) LIKE '%unable to inspect%'
              OR LOWER(resolution_description) LIKE '%unable to locate%'
              OR LOWER(resolution_description) LIKE '%no access%'
            THEN 'unable_to_inspect_or_locate'

            WHEN LOWER(resolution_description) LIKE '%issued a summons%'
              OR LOWER(resolution_description) LIKE '%issued violation%'
              OR LOWER(resolution_description) LIKE '%notice of violation%'
              OR LOWER(resolution_description) LIKE '%violation of law occurred%'
              OR LOWER(resolution_description) LIKE '%summons%'
            THEN 'violation_or_summons_issued'

            WHEN LOWER(resolution_description) LIKE '%repaired%'
              OR LOWER(resolution_description) LIKE '%collected%'
              OR LOWER(resolution_description) LIKE '%cleaned%'
              OR LOWER(resolution_description) LIKE '%removed%'
              OR LOWER(resolution_description) LIKE '%addressed%'
              OR LOWER(resolution_description) LIKE '%fixed%'
            THEN 'repaired_cleaned_or_collected'

            WHEN LOWER(resolution_description) LIKE '%further investigation%'
              OR LOWER(resolution_description) LIKE '%will visit%'
              OR LOWER(resolution_description) LIKE '%written notification%'
              OR LOWER(resolution_description) LIKE '%warning%'
            THEN 'follow_up_or_warning_issued'

            ELSE 'other'
        END AS disposition_category
    FROM requests
)
SELECT
    agency,
    disposition_category,
    COUNT(*) AS case_count
FROM classified
GROUP BY agency, disposition_category
ORDER BY case_count DESC;
