-- Check 5B: Validity — Gemini AI JSON Data Contract & Schema Drift Detection
-- Dimension: Validity | Severity: CRITICAL
SELECT
    payload_id AS record_id,
    schema_version,
    raw_json,
    'gemini_json_schema_drift' AS defect_type
FROM bronze.raw_gemini_payloads
WHERE json_extract_string(raw_json, '$.valor') IS NULL
   OR json_extract_string(raw_json, '$.categoria') IS NULL
   OR json_extract_string(raw_json, '$.data_competencia') IS NULL
   OR TRY_CAST(json_extract_string(raw_json, '$.valor') AS DOUBLE) IS NULL;
