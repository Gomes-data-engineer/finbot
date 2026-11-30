-- Silver: user goals. 'gasto' goals are monthly spending limits for one category.
SELECT
    CAST(id AS VARCHAR)                               AS goal_id,
    CAST(id_usuario AS VARCHAR)                       AS user_id,
    NULLIF(TRIM(CAST(id_categoria AS VARCHAR)), '')   AS category_id,
    TRIM(CAST(titulo AS VARCHAR))                     AS goal_title,
    CAST(valor_alvo AS DECIMAL(12,2))                 AS target_brl,
    CAST(data_limite AS DATE)                         AS deadline_date,
    CASE CAST(tipo AS VARCHAR)
        WHEN 'gasto' THEN 'spending_limit'
        WHEN 'economia' THEN 'savings'
        ELSE CAST(tipo AS VARCHAR)
    END                                               AS goal_type,
    CAST(_batch_id AS VARCHAR)                        AS source_batch_id
FROM {{ source('bronze', 'metas') }}
