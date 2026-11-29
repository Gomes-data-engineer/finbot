SELECT
    CAST(id AS VARCHAR) AS invoice_id,
    CAST(id_cartao AS VARCHAR) AS card_id,
    CAST(mes_referencia AS DATE) AS reference_month,
    CAST(valor_total AS DECIMAL(12,2)) AS reported_total_brl,
    CAST(valor_pago AS DECIMAL(12,2)) AS paid_amount_brl,
    CAST(status AS VARCHAR) AS invoice_status,
    CAST(_batch_id AS VARCHAR) AS source_batch_id
FROM {{ source('bronze', 'faturas') }}
