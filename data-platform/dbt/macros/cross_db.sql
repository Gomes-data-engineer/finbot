{#
  Cross-database helpers. Each macro has a default (DuckDB) version and a Postgres
  version; dbt picks the right one with adapter.dispatch based on the active target.
  Models call json_text(...) / safe_cast(...) and never contain engine-specific SQL.
#}

{# Read one top-level key from a JSON text column, as text (NULL if absent). #}
{% macro json_text(column, key) -%}
    {{ return(adapter.dispatch('json_text')(column, key)) }}
{%- endmacro %}

{% macro default__json_text(column, key) -%}
    json_extract_string({{ column }}, '$.{{ key }}')
{%- endmacro %}

{% macro postgres__json_text(column, key) -%}
    (CAST({{ column }} AS jsonb) ->> '{{ key }}')
{%- endmacro %}


{# Cast a text value to a number, returning NULL instead of failing when it isn't one. #}
{% macro safe_cast_number(expr, type) -%}
    {{ return(adapter.dispatch('safe_cast_number')(expr, type)) }}
{%- endmacro %}

{% macro default__safe_cast_number(expr, type) -%}
    TRY_CAST({{ expr }} AS {{ type }})
{%- endmacro %}

{% macro postgres__safe_cast_number(expr, type) -%}
    CASE WHEN ({{ expr }}) ~ '^\s*-?[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]+)?\s*$'
         THEN CAST({{ expr }} AS {{ type }}) END
{%- endmacro %}
