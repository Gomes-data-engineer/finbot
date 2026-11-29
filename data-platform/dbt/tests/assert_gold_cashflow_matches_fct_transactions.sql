-- Singular Test 1: Reconcile Gold Mart totals against Gold Fact table (0.00 variance allowed)
WITH fct_sum AS (
    SELECT COALESCE(SUM(amount_brl), 0) AS total_net
    FROM {{ ref('fct_transactions') }}
),
mart_sum AS (
    SELECT COALESCE(SUM(net_cashflow_brl), 0) AS total_net
    FROM {{ ref('mart_monthly_cashflow') }}
)
SELECT
    f.total_net AS fct_total_net,
    m.total_net AS mart_total_net,
    f.total_net - m.total_net AS variance
FROM fct_sum f
CROSS JOIN mart_sum m
WHERE ABS(f.total_net - m.total_net) > 0.001
