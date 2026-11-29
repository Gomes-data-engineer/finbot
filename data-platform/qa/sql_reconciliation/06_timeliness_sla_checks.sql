-- Check 6: Timeliness — Late-Arriving Transactions (registered > 15 days after competence)
-- Dimension: Timeliness | Severity: WARNING
SELECT
    id AS record_id,
    data_competencia,
    data_registro,
    DATEDIFF('day', CAST(data_competencia AS DATE), CAST(data_registro AS DATE)) AS lag_days,
    'late_arriving_transaction' AS defect_type
FROM bronze.transacoes
WHERE DATEDIFF('day', CAST(data_competencia AS DATE), CAST(data_registro AS DATE)) > 15;
