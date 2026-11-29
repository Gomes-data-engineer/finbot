SELECT
    CAST(id AS VARCHAR) AS installment_plan_id,
    CAST(total_parcelas AS INTEGER) AS total_installments,
    CAST(valor_total AS DECIMAL(12,2)) AS reported_total_brl,
    TRIM(CAST(descricao AS VARCHAR)) AS plan_description,
    CAST(_batch_id AS VARCHAR) AS source_batch_id
FROM {{ source('bronze', 'parcelamentos') }}
