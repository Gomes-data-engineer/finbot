-- Singular Test 2: Guarantee zero unrealistic future transactions reach Gold
SELECT
    transaction_id,
    competence_date
FROM {{ ref('fct_transactions') }}
WHERE competence_date > DATE '2027-12-31'
