-- Silver: rejected transactions, kept with the reason they failed (nothing is silently dropped)
SELECT
    transaction_id,
    user_id,
    description,
    amount_brl,
    competence_date,
    source_batch_id,
    ingested_at,
    quarantine_reason
FROM {{ ref('int_transactions_validated') }}
WHERE quarantine_reason IS NOT NULL
