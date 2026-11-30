-- Sanity rule for inflation adjustment: in the base month itself, "real" and "nominal"
-- must be identical (factor = 1). If not, the index math or the base-month choice is wrong.
SELECT user_id, month_start, nominal_expense_brl, real_expense_base_brl
FROM {{ ref('mart_real_spending') }}
WHERE month_start = base_month
  AND ABS(real_expense_base_brl - nominal_expense_brl) > 0.01
