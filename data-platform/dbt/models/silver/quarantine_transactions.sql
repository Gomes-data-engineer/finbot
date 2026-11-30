-- Silver Quarantine Table: Preserves every rejected Bronze transaction with exact failure reason
WITH raw_tx AS (
    SELECT
        CAST(id AS VARCHAR) AS transaction_id,
        CAST(id_usuario AS VARCHAR) AS user_id,
        NULLIF(TRIM(CAST(id_fatura AS VARCHAR)), '') AS invoice_id,
        NULLIF(TRIM(CAST(id_categoria AS VARCHAR)), '') AS category_id,
        TRIM(CAST(descricao AS VARCHAR)) AS description,
        CAST(valor AS DECIMAL(12,2)) AS amount_brl,
        CAST(data_competencia AS DATE) AS competence_date,
        CAST(_batch_id AS VARCHAR) AS source_batch_id,
        ROW_NUMBER() OVER (
            PARTITION BY id_usuario, descricao, valor, data_competencia, data_registro
            ORDER BY id
        ) AS natural_key_rn
    FROM {{ source('bronze', 'transacoes') }}
),
valid_invoices AS (
    SELECT invoice_id FROM {{ ref('stg_invoices') }}
)
SELECT
    t.transaction_id,
    t.user_id,
    t.description,
    t.amount_brl,
    t.competence_date,
    t.source_batch_id,
    CASE
        WHEN t.natural_key_rn > 1 THEN 'duplicate_event'
        WHEN t.category_id IS NULL THEN 'null_category'
        WHEN t.description IS NULL OR t.description = '' THEN 'empty_description'
        WHEN t.competence_date > DATE '{{ var("future_date_cutoff") }}' THEN 'invalid_future_date'
        WHEN t.invoice_id IS NOT NULL AND vi.invoice_id IS NULL THEN 'orphan_invoice_fk'
    END AS quarantine_reason
FROM raw_tx t
LEFT JOIN valid_invoices vi ON t.invoice_id = vi.invoice_id
WHERE t.natural_key_rn > 1
   OR t.category_id IS NULL
   OR t.description IS NULL
   OR t.description = ''
   OR t.competence_date > DATE '{{ var("future_date_cutoff") }}'
   OR (t.invoice_id IS NOT NULL AND vi.invoice_id IS NULL)
