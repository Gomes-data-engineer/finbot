-- Gold Data Quality Scorecard: Aggregates audit logs across all 6 DQ dimensions
SELECT
    dq_dimension,
    COUNT(*) AS total_checks_logged,
    SUM(CASE WHEN status = 'PASS' THEN 1 ELSE 0 END) AS passed_checks,
    SUM(CASE WHEN status = 'FAIL' THEN 1 ELSE 0 END) AS failed_checks,
    SUM(CASE WHEN status = 'WARN' THEN 1 ELSE 0 END) AS warn_checks,
    SUM(failed_rows) AS cumulative_failed_rows,
    ROUND(100.0 * SUM(CASE WHEN status = 'PASS' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2) AS pass_rate_pct
FROM {{ source('meta', 'dq_test_results') }}
GROUP BY dq_dimension
