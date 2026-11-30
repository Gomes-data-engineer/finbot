-- Grain test: mart_budget_vs_actual must have exactly one row per user x category x month.
-- A duplicated limit (two goals for the same category) would silently double the budget.
SELECT user_id, category_id, month_start, COUNT(*) AS n
FROM {{ ref('mart_budget_vs_actual') }}
GROUP BY user_id, category_id, month_start
HAVING COUNT(*) > 1
