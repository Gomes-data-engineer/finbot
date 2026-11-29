-- Singular Test 3: Row Conservation Law
-- Proves ZERO Bronze transactions are silently dropped:
-- COUNT(bronze.transacoes) MUST EQUAL COUNT(silver.stg_transactions) + COUNT(silver.quarantine_transactions)
WITH counts AS (
    SELECT
        (SELECT COUNT(*) FROM {{ source('bronze', 'transacoes') }}) AS bronze_cnt,
        (SELECT COUNT(*) FROM {{ ref('stg_transactions') }}) AS clean_cnt,
        (SELECT COUNT(*) FROM {{ ref('quarantine_transactions') }}) AS quarantine_cnt
)
SELECT *
FROM counts
WHERE bronze_cnt <> (clean_cnt + quarantine_cnt)
