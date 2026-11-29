{% snapshot snap_goals %}
{{
    config(
        target_schema='silver',
        unique_key='id',
        strategy='check',
        check_cols=['valor_alvo', 'valor_atual', 'data_limite']
    )
}}
SELECT * FROM {{ source('bronze', 'metas') }}
{% endsnapshot %}
