-- Gold dimension: one row per calendar day (grain = date_day).
-- Generated, not loaded: a recursive CTE counts days from the start date to the cutoff.
-- Every fact joins here, so "group by month / weekday / quarter" means the same thing everywhere.
WITH RECURSIVE days AS (
    SELECT CAST('{{ var("calendar_start_date") }}' AS DATE) AS date_day
    UNION ALL
    SELECT CAST(date_day + INTERVAL '1 day' AS DATE)
    FROM days
    WHERE date_day < CAST('{{ var("future_date_cutoff") }}' AS DATE)
)
SELECT
    date_day,
    CAST({{ dbt.date_trunc('month', 'date_day') }} AS DATE)        AS month_start,
    CAST(EXTRACT(YEAR FROM date_day) AS INTEGER)                    AS year_number,
    CAST(EXTRACT(QUARTER FROM date_day) AS INTEGER)                 AS quarter_number,
    CAST(EXTRACT(MONTH FROM date_day) AS INTEGER)                   AS month_number,
    CAST(EXTRACT(ISODOW FROM date_day) AS INTEGER)                  AS iso_day_of_week,
    CAST(EXTRACT(ISODOW FROM date_day) AS INTEGER) IN (6, 7)        AS is_weekend,
    CAST(CAST(EXTRACT(YEAR FROM date_day) AS INTEGER) AS VARCHAR) || '-'
        || LPAD(CAST(CAST(EXTRACT(MONTH FROM date_day) AS INTEGER) AS VARCHAR), 2, '0') AS year_month
FROM days
