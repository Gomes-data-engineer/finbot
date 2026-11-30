-- Silver (intermediate): every Bronze transaction, typed, with ONE validation verdict.
-- All transaction quality rules live here, once. stg_transactions keeps the rows with no
-- quarantine_reason; quarantine_transactions keeps the rest. Because both read this model,
-- they can never disagree, so Bronze = Silver + Quarantine holds by construction.
{{ config(materialized='view') }}

WITH typed AS (
    SELECT
        CAST(id AS VARCHAR)                                   AS transaction_id,
        CAST(id_usuario AS VARCHAR)                           AS user_id,
        CAST(id_conta AS VARCHAR)                             AS account_id,
        NULLIF(TRIM(CAST(id_fatura AS VARCHAR)), '')          AS invoice_id,
        NULLIF(TRIM(CAST(id_categoria AS VARCHAR)), '')       AS category_id,
        NULLIF(TRIM(CAST(id_parcelamento AS VARCHAR)), '')    AS installment_plan_id,
        -- Source CSV writes this as '1.0' (pandas float); go through DECIMAL so Postgres accepts it.
        CAST(CAST(NULLIF(CAST(parcela_atual AS VARCHAR), '') AS DECIMAL(10,2)) AS INTEGER) AS installment_number,
        TRIM(CAST(descricao AS VARCHAR))                      AS description,
        CAST(valor AS DECIMAL(12,2))                          AS amount_brl,
        CAST(data_competencia AS DATE)                        AS competence_date,
        CAST(data_registro AS TIMESTAMP)                      AS registered_at,
        CAST(confirmado AS BOOLEAN)                           AS is_confirmed,
        CAST(_batch_id AS VARCHAR)                            AS source_batch_id,
        CAST(_ingested_at AS TIMESTAMP)                       AS ingested_at,
        -- Same purchase reported twice (e.g. a double-tapped Telegram message).
        -- The FIRST one to arrive wins, so a later duplicate can never displace a row
        -- that an incremental Gold model has already published.
        ROW_NUMBER() OVER (
            PARTITION BY id_usuario, descricao, valor, data_competencia, data_registro
            ORDER BY _ingested_at, id
        ) AS natural_key_rn
    FROM {{ source('bronze', 'transacoes') }}
),
valid_invoices AS (
    SELECT invoice_id FROM {{ ref('stg_invoices') }}
)
SELECT
    t.*,
    CASE
        WHEN t.natural_key_rn > 1                                            THEN 'duplicate_event'
        WHEN t.category_id IS NULL                                           THEN 'null_category'
        WHEN t.description IS NULL OR t.description = ''                     THEN 'empty_description'
        WHEN t.competence_date > DATE '{{ var("future_date_cutoff") }}'      THEN 'invalid_future_date'
        WHEN t.invoice_id IS NOT NULL AND vi.invoice_id IS NULL              THEN 'orphan_invoice_fk'
    END AS quarantine_reason
FROM typed t
LEFT JOIN valid_invoices vi ON t.invoice_id = vi.invoice_id
