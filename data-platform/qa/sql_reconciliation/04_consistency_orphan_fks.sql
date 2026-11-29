-- Check 4: Consistency — Orphan Foreign Keys (id_fatura not found in bronze.faturas)
-- Dimension: Consistency | Severity: CRITICAL
SELECT
    t.id AS record_id,
    t.id_fatura AS orphan_fk,
    t.descricao,
    'orphan_id_fatura' AS defect_type
FROM bronze.transacoes t
LEFT JOIN bronze.faturas f ON t.id_fatura = f.id
WHERE t.id_fatura IS NOT NULL
  AND TRIM(CAST(t.id_fatura AS VARCHAR)) <> ''
  AND f.id IS NULL;
