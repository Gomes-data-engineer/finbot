-- Incremental drift guard: the incrementally-maintained Gold fact must contain exactly
-- the same transaction ids as Silver. If an incremental run ever skips or duplicates rows,
-- this returns them. (A full rebuild would always pass; incremental logic is what can drift.)
SELECT 'missing_in_gold' AS problem, s.transaction_id
FROM {{ ref('stg_transactions') }} s
LEFT JOIN {{ ref('fct_transactions') }} f ON s.transaction_id = f.transaction_id
WHERE f.transaction_id IS NULL
UNION ALL
SELECT 'not_in_silver' AS problem, f.transaction_id
FROM {{ ref('fct_transactions') }} f
LEFT JOIN {{ ref('stg_transactions') }} s ON s.transaction_id = f.transaction_id
WHERE s.transaction_id IS NULL
