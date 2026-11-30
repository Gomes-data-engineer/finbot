-- Gold fact: one row per valid transaction (grain = transaction_id).
--
-- Incremental: the first run (or `dbt build --full-refresh`) builds the whole table.
-- Later runs only process Silver rows ingested after the newest row already here,
-- minus a lookback window, and upsert them by transaction_id (delete + insert).
-- The lookback re-reads a few recent days on purpose: re-processing a row is harmless
-- (same key, same values), missing one is not.
{{
    config(
        materialized='incremental',
        unique_key='transaction_id',
        incremental_strategy='delete+insert',
        on_schema_change='fail'
    )
}}

SELECT
    CAST(t.transaction_id AS VARCHAR)                         AS transaction_id,
    CAST(t.user_id AS VARCHAR)                                AS user_id,
    CAST(t.category_id AS VARCHAR)                            AS category_id,
    CAST(c.category_name AS VARCHAR)                          AS category_name,
    CAST(t.invoice_id AS VARCHAR)                             AS invoice_id,
    CAST(t.installment_plan_id AS VARCHAR)                    AS installment_plan_id,
    CAST(t.description AS VARCHAR)                            AS description,
    CAST(t.amount_brl AS DECIMAL(12,2))                       AS amount_brl,
    CAST(t.transaction_type AS VARCHAR)                       AS transaction_type,
    CAST(t.competence_date AS DATE)                           AS competence_date,
    CAST({{ dbt.date_trunc('month', 't.competence_date') }} AS DATE) AS competence_month,
    CAST(t.reporting_lag_days AS INTEGER)                     AS reporting_lag_days,
    CAST(t.source_batch_id AS VARCHAR)                        AS source_batch_id,
    CAST(t.ingested_at AS TIMESTAMP)                          AS ingested_at
FROM {{ ref('stg_transactions') }} t
LEFT JOIN {{ ref('dim_categories') }} c ON t.category_id = c.category_id

{% if is_incremental() %}
WHERE t.ingested_at > (
    SELECT {{ dbt.dateadd('day', -var('incremental_lookback_days'), 'MAX(ingested_at)') }}
    FROM {{ this }}
)
{% endif %}
