-- Gold mart: monthly spending limit vs. actual spend, per user and category.
-- Grain = user_id x category_id x month_start.
--
-- The "spine" (every limit x every month in the data range) is built first, and actual
-- spend is LEFT JOINed onto it. Without the spine, a month where someone spent nothing in a
-- category would simply be missing, and "R$ 0 spent, well within the limit" is exactly the
-- row a budget report needs.
WITH limits AS (
    SELECT user_id, category_id, target_brl AS monthly_limit_brl
    FROM {{ ref('stg_goals') }}
    WHERE goal_type = 'spending_limit' AND category_id IS NOT NULL
),
months AS (
    SELECT DISTINCT d.month_start
    FROM {{ ref('dim_date') }} d
    WHERE d.month_start BETWEEN (SELECT MIN(competence_month) FROM {{ ref('fct_transactions') }})
                            AND (SELECT MAX(competence_month) FROM {{ ref('fct_transactions') }})
),
spine AS (
    SELECT l.user_id, l.category_id, l.monthly_limit_brl, m.month_start
    FROM limits l CROSS JOIN months m
),
actuals AS (
    SELECT user_id, category_id, competence_month AS month_start,
           SUM(ABS(amount_brl)) AS actual_spend_brl
    FROM {{ ref('fct_transactions') }}
    WHERE transaction_type = 'expense'
    GROUP BY user_id, category_id, competence_month
)
SELECT
    s.user_id,
    s.category_id,
    c.category_name,
    s.month_start,
    s.monthly_limit_brl,
    CAST(COALESCE(a.actual_spend_brl, 0) AS DECIMAL(12,2))                        AS actual_spend_brl,
    CAST(s.monthly_limit_brl - COALESCE(a.actual_spend_brl, 0) AS DECIMAL(12,2))  AS remaining_brl,
    CAST(ROUND(100.0 * COALESCE(a.actual_spend_brl, 0) / NULLIF(s.monthly_limit_brl, 0), 1) AS DECIMAL(6,1)) AS pct_of_limit_used,
    CASE
        WHEN COALESCE(a.actual_spend_brl, 0) > s.monthly_limit_brl        THEN 'over_limit'
        WHEN COALESCE(a.actual_spend_brl, 0) >= 0.8 * s.monthly_limit_brl THEN 'near_limit'
        ELSE 'within_limit'
    END AS budget_status
FROM spine s
LEFT JOIN actuals a
       ON a.user_id = s.user_id AND a.category_id = s.category_id AND a.month_start = s.month_start
LEFT JOIN {{ ref('dim_categories') }} c ON c.category_id = s.category_id
