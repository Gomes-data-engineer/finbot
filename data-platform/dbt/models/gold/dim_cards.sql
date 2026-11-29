SELECT
    card_id,
    user_id,
    card_name,
    credit_limit_brl,
    is_invalid_limit,
    closing_day,
    due_day,
    card_network
FROM {{ ref('stg_cards') }}
