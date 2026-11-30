SELECT
    CAST(id AS VARCHAR) AS card_id,
    CAST(id_usuario AS VARCHAR) AS user_id,
    CAST(nome AS VARCHAR) AS card_name,
    CASE WHEN CAST(limite AS DOUBLE PRECISION) > 0 THEN CAST(limite AS DECIMAL(12,2)) ELSE NULL END AS credit_limit_brl,
    CAST(limite AS DOUBLE PRECISION) <= 0 AS is_invalid_limit,
    CAST(dia_fechamento AS INTEGER) AS closing_day,
    CAST(dia_vencimento AS INTEGER) AS due_day,
    CAST(bandeira AS VARCHAR) AS card_network,
    CAST(_batch_id AS VARCHAR) AS source_batch_id
FROM {{ source('bronze', 'cartoes') }}
