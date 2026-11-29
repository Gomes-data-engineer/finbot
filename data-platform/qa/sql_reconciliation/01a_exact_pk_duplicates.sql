-- Check 1A: Exact Primary Key Duplicates in bronze.transacoes
-- Dimension: Uniqueness | Severity: CRITICAL
SELECT
    id AS record_id,
    COUNT(*) AS occurrence_count,
    'exact_pk_duplicate' AS defect_type
FROM bronze.transacoes
GROUP BY id
HAVING COUNT(*) > 1;
