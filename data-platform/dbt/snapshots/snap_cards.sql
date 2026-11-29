{% snapshot snap_cards %}
{{
    config(
        target_schema='silver',
        unique_key='id',
        strategy='check',
        check_cols=['limite', 'dia_fechamento', 'dia_vencimento', 'nome']
    )
}}
SELECT * FROM {{ source('bronze', 'cartoes') }}
{% endsnapshot %}
