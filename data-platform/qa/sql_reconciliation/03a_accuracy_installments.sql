-- Check 3A: Accuracy — Parent Installment Plan Total vs. Sum of Child Transactions
-- Dimension: Accuracy | Severity: CRITICAL
WITH dedup_tx AS (
    SELECT DISTINCT id, id_parcelamento, valor
    FROM bronze.transacoes
    WHERE id_parcelamento IS NOT NULL
)
SELECT
    p.id AS record_id,
    p.descricao,
    ROUND(CAST(p.valor_total AS DOUBLE), 2) AS parent_total,
    ROUND(COALESCE(ABS(SUM(CAST(t.valor AS DOUBLE))), 0), 2) AS child_sum,
    ROUND(CAST(p.valor_total AS DOUBLE) - COALESCE(ABS(SUM(CAST(t.valor AS DOUBLE))), 0), 2) AS variance_brl,
    'installment_sum_mismatch' AS defect_type
FROM bronze.parcelamentos p
LEFT JOIN dedup_tx t ON t.id_parcelamento = p.id
GROUP BY p.id, p.descricao, p.valor_total
HAVING ABS(CAST(p.valor_total AS DOUBLE) - COALESCE(ABS(SUM(CAST(t.valor AS DOUBLE))), 0)) > 0.01;
