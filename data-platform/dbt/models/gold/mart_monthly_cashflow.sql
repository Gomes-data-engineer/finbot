-- Gold Analytics Mart: Monthly Cashflow (consumed by BI / Dashboard / Legacy Regression)
SELECT
    user_id,
    competence_month,
    COUNT(*) AS transaction_count,
    CAST(SUM(CASE WHEN transaction_type = 'income' THEN amount_brl ELSE 0 END) AS DECIMAL(12,2)) AS total_income_brl,
    CAST(SUM(CASE WHEN transaction_type = 'expense' THEN ABS(amount_brl) ELSE 0 END) AS DECIMAL(12,2)) AS total_expense_brl,
    CAST(SUM(amount_brl) AS DECIMAL(12,2)) AS net_cashflow_brl
FROM {{ ref('fct_transactions') }}
GROUP BY user_id, competence_month
