-- Check 1B: Natural Business-Key Duplicates (e.g., Telegram webhook retry with new UUID)
-- Dimension: Uniqueness | Severity: CRITICAL
WITH ranked AS (
    SELECT
        id,
        id_usuario,
        descricao,
        valor,
        data_competencia,
        data_registro,
        ROW_NUMBER() OVER (
            PARTITION BY id_usuario, descricao, valor, data_competencia, data_registro
            ORDER BY id
        ) AS rn
    FROM bronze.transacoes
    WHERE id NOT IN (
        SELECT id FROM bronze.transacoes GROUP BY id HAVING COUNT(*) > 1
    )
)
SELECT
    id AS record_id,
    descricao,
    valor,
    'natural_key_duplicate' AS defect_type
FROM ranked
WHERE rn > 1;
