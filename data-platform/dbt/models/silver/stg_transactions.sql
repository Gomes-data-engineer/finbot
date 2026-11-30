-- Silver Staging Transactions: Deduplicated & Clean (quarantined rows excluded)
WITH raw_tx AS (
    SELECT
        CAST(id AS VARCHAR) AS transaction_id,
        CAST(id_usuario AS VARCHAR) AS user_id,
        CAST(id_conta AS VARCHAR) AS account_id,
        NULLIF(TRIM(CAST(id_fatura AS VARCHAR)), '') AS invoice_id,
        NULLIF(TRIM(CAST(id_categoria AS VARCHAR)), '') AS category_id,
        NULLIF(TRIM(CAST(id_parcelamento AS VARCHAR)), '') AS installment_plan_id,
        CAST(parcela_atual AS INTEGER) AS installment_number,
        TRIM(CAST(descricao AS VARCHAR)) AS description,
        CAST(valor AS DECIMAL(12,2)) AS amount_brl,
        CAST(data_competencia AS DATE) AS competence_date,
        CAST(data_registro AS TIMESTAMP) AS registered_at,
        CAST(confirmado AS BOOLEAN) AS is_confirmed,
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
    t.account_id,
    t.invoice_id,
    t.category_id,
    t.installment_plan_id,
    t.installment_number,
    t.description,
    t.amount_brl,
    CASE WHEN t.amount_brl >= 0 THEN 'income' ELSE 'expense' END AS transaction_type,
    t.competence_date,
    t.registered_at,
    DATEDIFF('day', t.competence_date, CAST(t.registered_at AS DATE)) AS reporting_lag_days,
    t.is_confirmed,
    t.source_batch_id
FROM raw_tx t
LEFT JOIN valid_invoices vi ON t.invoice_id = vi.invoice_id
WHERE t.natural_key_rn = 1
  AND t.category_id IS NOT NULL
  AND t.description IS NOT NULL
  AND t.description <> ''
  AND t.competence_date <= DATE '{{ var("future_date_cutoff") }}'
  AND (t.invoice_id IS NULL OR vi.invoice_id IS NOT NULL)
