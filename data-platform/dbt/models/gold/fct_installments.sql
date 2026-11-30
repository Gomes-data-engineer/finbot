-- Gold fact: one row per installment payment (grain = transaction_id of an installment).
-- Answers "how much of my future income is already committed?" The plain transactions
-- fact can't show that directly, because a 3x purchase is three unrelated rows there.
SELECT
    f.transaction_id,
    f.installment_plan_id,
    f.user_id,
    p.plan_description,
    CAST(t.installment_number AS INTEGER)                          AS installment_number,
    p.total_installments,
    p.total_installments - t.installment_number                    AS installments_remaining_after,
    CAST(ABS(f.amount_brl) AS DECIMAL(12,2))                       AS installment_amount_brl,
    p.reported_total_brl                                           AS plan_total_brl,
    f.competence_date,
    f.competence_month
FROM {{ ref('fct_transactions') }} f
JOIN {{ ref('stg_transactions') }} t      ON t.transaction_id = f.transaction_id
JOIN {{ ref('stg_installment_plans') }} p ON p.installment_plan_id = f.installment_plan_id
WHERE f.installment_plan_id IS NOT NULL
