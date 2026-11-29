-- Check 2: Completeness — Missing category or blank description in bronze.transacoes
-- Dimension: Completeness | Severity: CRITICAL
SELECT
    id AS record_id,
    id_categoria,
    descricao,
    CASE
        WHEN id_categoria IS NULL OR TRIM(CAST(id_categoria AS VARCHAR)) = '' THEN 'null_id_categoria'
        ELSE 'empty_descricao'
    END AS defect_type
FROM bronze.transacoes
WHERE id_categoria IS NULL
   OR TRIM(CAST(id_categoria AS VARCHAR)) = ''
   OR descricao IS NULL
   OR TRIM(CAST(descricao AS VARCHAR)) = '';
