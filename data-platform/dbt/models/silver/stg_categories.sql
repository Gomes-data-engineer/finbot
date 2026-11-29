SELECT
    CAST(id AS VARCHAR) AS category_id,
    TRIM(CAST(nome AS VARCHAR)) AS category_name,
    CAST(icone AS VARCHAR) AS icon,
    CAST(cor AS VARCHAR) AS color_hex,
    CAST(_batch_id AS VARCHAR) AS source_batch_id
FROM {{ source('bronze', 'categorias') }}
