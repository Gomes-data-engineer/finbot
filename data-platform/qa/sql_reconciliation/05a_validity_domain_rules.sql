-- Check 5A: Validity — Negative Credit Card Limits & Unrealistic Future Dates
-- Dimension: Validity | Severity: CRITICAL
SELECT
    id AS record_id,
    'bronze.cartoes' AS table_name,
    CAST(limite AS VARCHAR) AS bad_value,
    'negative_credit_limit' AS defect_type
FROM bronze.cartoes
WHERE CAST(limite AS DOUBLE) <= 0

UNION ALL

SELECT
    id AS record_id,
    'bronze.transacoes' AS table_name,
    CAST(data_competencia AS VARCHAR) AS bad_value,
    'unrealistic_future_date' AS defect_type
FROM bronze.transacoes
WHERE CAST(data_competencia AS DATE) > DATE '2027-12-31';
