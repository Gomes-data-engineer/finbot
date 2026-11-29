-- Silver Gemini AI Events: Validates semi-structured JSON against Data Contract v1.0
SELECT
    CAST(payload_id AS VARCHAR) AS payload_id,
    CAST(id_usuario AS VARCHAR) AS user_id,
    CAST(schema_version AS VARCHAR) AS schema_version,
    json_extract_string(raw_json, '$.transaction_id') AS transaction_id,
    json_extract_string(raw_json, '$.descricao') AS parsed_description,
    TRY_CAST(json_extract_string(raw_json, '$.valor') AS DECIMAL(12,2)) AS parsed_amount_brl,
    json_extract_string(raw_json, '$.categoria') AS parsed_category,
    TRY_CAST(json_extract_string(raw_json, '$.confidence') AS DOUBLE) AS ai_confidence,
    (
        json_extract_string(raw_json, '$.valor') IS NULL
        OR json_extract_string(raw_json, '$.categoria') IS NULL
        OR json_extract_string(raw_json, '$.data_competencia') IS NULL
        OR TRY_CAST(json_extract_string(raw_json, '$.valor') AS DOUBLE) IS NULL
    ) AS is_schema_drift,
    CAST(_batch_id AS VARCHAR) AS source_batch_id
FROM {{ source('bronze', 'raw_gemini_payloads') }}
