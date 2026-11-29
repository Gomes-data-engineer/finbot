SELECT
    CAST(id AS VARCHAR) AS user_id,
    CAST(id_telegram AS BIGINT) AS telegram_id_masked,
    CAST(email AS VARCHAR) AS email_masked,
    CAST(nome AS VARCHAR) AS user_name,
    CAST(data_criacao AS TIMESTAMP) AS created_at,
    CAST(_batch_id AS VARCHAR) AS source_batch_id
FROM {{ source('bronze', 'usuarios') }}
