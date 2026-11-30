-- Silver Gemini AI events: parse the raw JSON payload and flag schema drift (data contract v1.0).
-- json_text / safe_cast_number are cross-database macros (macros/cross_db.sql).
WITH parsed AS (
    SELECT
        CAST(payload_id AS VARCHAR)                       AS payload_id,
        CAST(id_usuario AS VARCHAR)                       AS user_id,
        CAST(schema_version AS VARCHAR)                   AS schema_version,
        {{ json_text('raw_json', 'transaction_id') }}     AS transaction_id,
        {{ json_text('raw_json', 'descricao') }}          AS parsed_description,
        {{ json_text('raw_json', 'valor') }}              AS raw_amount,
        {{ json_text('raw_json', 'categoria') }}          AS parsed_category,
        {{ json_text('raw_json', 'confidence') }}         AS raw_confidence,
        {{ json_text('raw_json', 'data_competencia') }}   AS raw_competence_date,
        CAST(_batch_id AS VARCHAR)                        AS source_batch_id
    FROM {{ source('bronze', 'raw_gemini_payloads') }}
)
SELECT
    payload_id,
    user_id,
    schema_version,
    transaction_id,
    parsed_description,
    {{ safe_cast_number('raw_amount', 'DECIMAL(12,2)') }}      AS parsed_amount_brl,
    parsed_category,
    {{ safe_cast_number('raw_confidence', 'DOUBLE PRECISION') }} AS ai_confidence,
    (
        raw_amount IS NULL
        OR parsed_category IS NULL
        OR raw_competence_date IS NULL
        OR {{ safe_cast_number('raw_amount', 'DOUBLE PRECISION') }} IS NULL
    ) AS is_schema_drift,
    source_batch_id
FROM parsed
