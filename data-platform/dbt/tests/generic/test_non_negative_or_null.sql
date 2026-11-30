{% test non_negative_or_null(model, column_name) %}
SELECT *
FROM {{ model }}
WHERE {{ column_name }} IS NOT NULL
  AND CAST({{ column_name }} AS DOUBLE PRECISION) < 0
{% endtest %}
