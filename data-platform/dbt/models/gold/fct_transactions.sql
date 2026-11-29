SELECT
    CAST(t.transaction_id AS VARCHAR) AS transaction_id,
    CAST(t.user_id AS VARCHAR) AS user_id,
    CAST(t.category_id AS VARCHAR) AS category_id,
    CAST(c.category_name AS VARCHAR) AS category_name,
    CAST(t.invoice_id AS VARCHAR) AS invoice_id,
    CAST(t.installment_plan_id AS VARCHAR) AS installment_plan_id,
    CAST(t.description AS VARCHAR) AS description,
    CAST(t.amount_brl AS DECIMAL(12,2)) AS amount_brl,
    CAST(t.transaction_type AS VARCHAR) AS transaction_type,
    CAST(t.competence_date AS DATE) AS competence_date,
    CAST(DATE_TRUNC('month', t.competence_date) AS DATE) AS competence_month,
    CAST(t.reporting_lag_days AS INTEGER) AS reporting_lag_days,
    CAST(t.source_batch_id AS VARCHAR) AS source_batch_id
FROM {{ ref('stg_transactions') }} t
LEFT JOIN {{ ref('dim_categories') }} c ON t.category_id = c.category_id
