-- Silver: monthly IPCA from the Banco Central (one row per month).
-- The API sends dates as 'dd/mm/yyyy' text. Rebuilding them with SUBSTRING works on every
-- engine, unlike strptime (DuckDB) / to_date (Postgres).
SELECT
    CAST(
        SUBSTRING(CAST(data AS VARCHAR), 7, 4) || '-' || SUBSTRING(CAST(data AS VARCHAR), 4, 2) || '-01'
        AS DATE
    )                                              AS month_start,
    CAST(valor AS DECIMAL(8,4))                    AS ipca_pct,
    CAST(series_id AS INTEGER)                     AS bcb_series_id,
    CAST(_source AS VARCHAR)                       AS source_system,
    CAST(_batch_id AS VARCHAR)                     AS source_batch_id
FROM {{ source('bronze', 'bcb_ipca_monthly') }}
