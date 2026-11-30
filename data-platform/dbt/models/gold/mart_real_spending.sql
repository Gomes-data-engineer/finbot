-- Gold mart: monthly spending in nominal reais AND in "today's reais" (inflation-adjusted).
-- Grain = user_id x month_start.
--
-- Why: R$ 1,000 spent in June buys less in November, because prices rose in between.
-- To compare months fairly, every month's spending is restated in the money of the
-- latest month in the data (the "base month"), using the official IPCA.
--
-- How:
--   1. Price index per month = running product of (1 + IPCA%/100).
--      SQL has no PRODUCT() aggregate, so: product = EXP(SUM(LN(x))).
--   2. real_value = nominal_value * index(base month) / index(spending month).
--   3. IPCA is published ~10 days after a month ends, so the newest month may not have a
--      value yet. Such months reuse the last published index (i.e. assume 0% inflation
--      for now) and are flagged is_ipca_estimated = true. The next run fixes them.
WITH ipca AS (
    SELECT
        month_start,
        ipca_pct,
        EXP(SUM(LN(1 + ipca_pct / 100.0)) OVER (ORDER BY month_start
                                                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)) AS price_index
    FROM {{ ref('stg_bcb_ipca') }}
),
latest_published AS (
    SELECT price_index AS last_index
    FROM ipca
    WHERE month_start = (SELECT MAX(month_start) FROM ipca)
),
spend AS (
    SELECT user_id, competence_month AS month_start, total_expense_brl AS nominal_expense_brl
    FROM {{ ref('mart_monthly_cashflow') }}
),
indexed AS (
    SELECT
        s.user_id,
        s.month_start,
        s.nominal_expense_brl,
        i.ipca_pct,
        COALESCE(i.price_index, lp.last_index) AS price_index,
        i.price_index IS NULL                  AS is_ipca_estimated
    FROM spend s
    LEFT JOIN ipca i ON i.month_start = s.month_start
    CROSS JOIN latest_published lp
),
base AS (
    SELECT price_index AS base_index, month_start AS base_month
    FROM indexed
    WHERE month_start = (SELECT MAX(month_start) FROM indexed)
    LIMIT 1
)
SELECT
    x.user_id,
    x.month_start,
    b.base_month,
    x.nominal_expense_brl,
    CAST(x.ipca_pct AS DECIMAL(8,4))                                          AS ipca_month_pct,
    CAST(b.base_index / x.price_index AS DECIMAL(12,6))                       AS inflation_factor_to_base,
    CAST(x.nominal_expense_brl * b.base_index / x.price_index AS DECIMAL(12,2)) AS real_expense_base_brl,
    x.is_ipca_estimated
FROM indexed x
CROSS JOIN base b
