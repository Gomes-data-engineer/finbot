-- Check 3B: Accuracy — Credit Card Invoice Total vs. Sum of Linked Credit Transactions
-- Dimension: Accuracy | Severity: CRITICAL
WITH dedup_tx AS (
    SELECT
        id,
        id_fatura,
        valor,
        ROW_NUMBER() OVER (
            PARTITION BY id_usuario, descricao, valor, data_competencia, data_registro
            ORDER BY id
        ) AS rn
    FROM bronze.transacoes
    WHERE id_fatura IS NOT NULL
)
SELECT
    f.id AS record_id,
    f.mes_referencia,
    ROUND(CAST(f.valor_total AS DOUBLE), 2) AS invoice_total,
    ROUND(COALESCE(ABS(SUM(CAST(t.valor AS DOUBLE))), 0), 2) AS linked_tx_sum,
    ROUND(CAST(f.valor_total AS DOUBLE) - COALESCE(ABS(SUM(CAST(t.valor AS DOUBLE))), 0), 2) AS variance_brl,
    'invoice_total_mismatch' AS defect_type
FROM bronze.faturas f
LEFT JOIN dedup_tx t ON t.id_fatura = f.id AND t.rn = 1
GROUP BY f.id, f.mes_referencia, f.valor_total
HAVING ABS(CAST(f.valor_total AS DOUBLE) - COALESCE(ABS(SUM(CAST(t.valor AS DOUBLE))), 0)) > 0.01;
