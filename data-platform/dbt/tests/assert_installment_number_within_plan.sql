-- Validity: installment k of an n-installment plan must satisfy 1 <= k <= n.
SELECT transaction_id, installment_number, total_installments
FROM {{ ref('fct_installments') }}
WHERE installment_number < 1 OR installment_number > total_installments
