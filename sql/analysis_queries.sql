-- 1. Weekly created, closed, and net flow by repository.
WITH created AS (
    SELECT repo_full_name, created_week AS week_start, COUNT(*) AS created_count
    FROM issues
    GROUP BY repo_full_name, created_week
),
closed AS (
    SELECT repo_full_name, closed_week AS week_start, COUNT(*) AS closed_count
    FROM issues
    WHERE closed_week IS NOT NULL
    GROUP BY repo_full_name, closed_week
)
SELECT
    COALESCE(c.repo_full_name, cl.repo_full_name) AS repo_full_name,
    COALESCE(c.week_start, cl.week_start) AS week_start,
    COALESCE(c.created_count, 0) AS created_count,
    COALESCE(cl.closed_count, 0) AS closed_count,
    COALESCE(c.created_count, 0) - COALESCE(cl.closed_count, 0) AS net_flow
FROM created c
FULL OUTER JOIN closed cl
    ON c.repo_full_name = cl.repo_full_name
    AND c.week_start = cl.week_start;

-- 2. Weekly backlog by repository.
WITH weeks AS (
    SELECT DISTINCT created_week AS week_start FROM issues
    UNION
    SELECT DISTINCT closed_week AS week_start FROM issues WHERE closed_week IS NOT NULL
)
SELECT
    r.repo_full_name,
    w.week_start,
    COUNT(i.issue_number) AS backlog_count
FROM repositories r
CROSS JOIN weeks w
LEFT JOIN issues i
    ON i.repo_full_name = r.repo_full_name
    AND i.created_at <= datetime(w.week_start, '+7 days')
    AND (i.closed_at IS NULL OR i.closed_at > datetime(w.week_start, '+7 days'))
GROUP BY r.repo_full_name, w.week_start;

-- 3. P50/P90 close hours by repository and label group.
WITH ranked AS (
    SELECT
        repo_full_name,
        label_group,
        close_hours,
        PERCENT_RANK() OVER (
            PARTITION BY repo_full_name, label_group
            ORDER BY close_hours
        ) AS percentile_rank
    FROM issues
    WHERE close_hours IS NOT NULL
)
SELECT
    repo_full_name,
    label_group,
    MIN(CASE WHEN percentile_rank >= 0.50 THEN close_hours END) AS p50_close_hours,
    MIN(CASE WHEN percentile_rank >= 0.90 THEN close_hours END) AS p90_close_hours
FROM ranked
GROUP BY repo_full_name, label_group;

-- 4. Long backlog count and share by repository and label group.
SELECT
    repo_full_name,
    label_group,
    SUM(CASE WHEN long_backlog THEN 1 ELSE 0 END) AS long_backlog_count,
    1.0 * SUM(CASE WHEN long_backlog THEN 1 ELSE 0 END) / COUNT(*) AS long_backlog_share
FROM issues
GROUP BY repo_full_name, label_group;

-- 5. Close duration comparison with and without maintainer response.
SELECT
    repo_full_name,
    has_maintainer_response,
    COUNT(*) AS closed_issue_count,
    AVG(close_hours) AS avg_close_hours
FROM issues
WHERE close_hours IS NOT NULL
GROUP BY repo_full_name, has_maintainer_response;

-- 6. Anomaly contribution table by repository and label group.
-- This is materialized by Python in results/tables/anomaly_drilldown.csv.
SELECT
    repo_full_name,
    label_group,
    COUNT(*) AS issue_count,
    SUM(CASE WHEN close_hours IS NOT NULL THEN 1 ELSE 0 END) AS closed_count,
    AVG(close_hours) AS avg_close_hours
FROM issues
GROUP BY repo_full_name, label_group;

-- 7. Top 20 slowest closed issues per repository.
WITH ranked AS (
    SELECT
        repo_full_name,
        issue_number,
        created_at,
        closed_at,
        label_group,
        close_hours,
        ROW_NUMBER() OVER (
            PARTITION BY repo_full_name
            ORDER BY close_hours DESC
        ) AS row_number
    FROM issues
    WHERE close_hours IS NOT NULL
)
SELECT
    repo_full_name,
    issue_number,
    created_at,
    closed_at,
    label_group,
    close_hours
FROM ranked
WHERE row_number <= 20
ORDER BY repo_full_name, close_hours DESC;
