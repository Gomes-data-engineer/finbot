SELECT
    user_id,
    user_name,
    email_masked,
    created_at,
    source_batch_id
FROM {{ ref('stg_users') }}
