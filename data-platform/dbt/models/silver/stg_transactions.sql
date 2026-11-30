-- Silver: clean transactions (rows that passed every rule in int_transactions_validated)
SELECT
    transaction_id,
    user_id,
    account_id,
    invoice_id,
    category_id,
    installment_plan_id,
    installment_number,
    description,
    amount_brl,
    CASE WHEN amount_brl >= 0 THEN 'income' ELSE 'expense' END AS transaction_type,
    competence_date,
    registered_at,
    {{ dbt.datediff("competence_date", "CAST(registered_at AS DATE)", "day") }} AS reporting_lag_days,
    is_confirmed,
    source_batch_id,
    ingested_at
FROM {{ ref('int_transactions_validated') }}
WHERE quarantine_reason IS NULL
