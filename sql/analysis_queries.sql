-- 1. Weekly created, closed, and net flow by repository, label, and comments bucket.
WITH weekly AS (
    SELECT
        repo_full_name,
        label_group,
        comments_bucket,
        created_week AS week_start,
        COUNT(*) AS created_count,
        0 AS closed_count
    FROM issues
    GROUP BY repo_full_name, label_group, comments_bucket, created_week
    UNION ALL
    SELECT
        repo_full_name,
        label_group,
        comments_bucket,
        closed_week AS week_start,
        0 AS created_count,
        COUNT(*) AS closed_count
    FROM issues
    WHERE closed_week IS NOT NULL
    GROUP BY repo_full_name, label_group, comments_bucket, closed_week
)
SELECT
    repo_full_name,
    label_group,
    comments_bucket,
    week_start,
    SUM(created_count) AS created_count,
    SUM(closed_count) AS closed_count,
    SUM(created_count) - SUM(closed_count) AS net_flow
FROM weekly
GROUP BY repo_full_name, label_group, comments_bucket, week_start;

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

-- 3. P50/P90 close hours by repository, label group, and comments bucket.
WITH ranked AS (
    SELECT
        repo_full_name,
        label_group,
        comments_bucket,
        close_hours,
        PERCENT_RANK() OVER (
            PARTITION BY repo_full_name, label_group, comments_bucket
            ORDER BY close_hours
        ) AS percentile_rank
    FROM issues
    WHERE close_hours IS NOT NULL
)
SELECT
    repo_full_name,
    label_group,
    comments_bucket,
    MIN(CASE WHEN percentile_rank >= 0.50 THEN close_hours END) AS p50_close_hours,
    MIN(CASE WHEN percentile_rank >= 0.90 THEN close_hours END) AS p90_close_hours
FROM ranked
GROUP BY repo_full_name, label_group, comments_bucket;

-- 4. Long backlog count and share by repository, label group, and comments bucket.
SELECT
    repo_full_name,
    label_group,
    comments_bucket,
    SUM(CASE WHEN long_backlog THEN 1 ELSE 0 END) AS long_backlog_count,
    1.0 * SUM(CASE WHEN long_backlog THEN 1 ELSE 0 END) / COUNT(*) AS long_backlog_share
FROM issues
GROUP BY repo_full_name, label_group, comments_bucket;

-- 5. Comments bucket lifecycle summary.
SELECT
    repo_full_name,
    label_group,
    comments_bucket,
    COUNT(*) AS issue_count,
    SUM(CASE WHEN close_hours IS NOT NULL THEN 1 ELSE 0 END) AS closed_count,
    AVG(close_hours) AS avg_close_hours
FROM issues
GROUP BY repo_full_name, label_group, comments_bucket;

-- 6. Top 20 slowest closed issues per repository.
WITH ranked AS (
    SELECT
        repo_full_name,
        issue_number,
        created_at,
        closed_at,
        label_group,
        comments_bucket,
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
    comments_bucket,
    close_hours
FROM ranked
WHERE row_number <= 20
ORDER BY repo_full_name, close_hours DESC;
