SELECT
    category_id,
    category_name,
    icon,
    color_hex
FROM {{ ref('stg_categories') }}
