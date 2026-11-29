# Data Defect Report & Root Cause Analysis (RCA) Template

Use this template whenever a SQL reconciliation check, dbt test, or CI/CD quality gate fails.

---

## Defect Header
- **Defect ID:** `DQ-YYYYMMDD-XXX`
- **Severity:** `CRITICAL` | `HIGH` | `MEDIUM` | `LOW`
- **DQ Dimension:** `Uniqueness` | `Completeness` | `Accuracy` | `Consistency` | `Validity` | `Timeliness`
- **Detected In Layer:** `Bronze` | `Silver` | `Gold` | `BI/UI`
- **Batch ID:** `batch_YYYYMMDD_HHMMSS_xxxxxx`
- **Affected Table(s):** `bronze.<table_name>` → `gold.<mart_name>`
- **Owner / Assignee:** Data Engineering / App Engineering

## 1. Summary & Business Impact
> *Example:* 2 installment plans in `bronze.parcelamentos` report a `valor_total` inflated by R$ 150.00 compared to the sum of their child installments in `bronze.transacoes`, causing monthly commitment dashboards to overstate debt by R$ 300.00.

## 2. Reproducible SQL Evidence
```sql
SELECT
    p.id AS installment_plan_id,
    p.valor_total AS parent_total,
    ABS(SUM(t.valor)) AS child_sum,
    p.valor_total - ABS(SUM(t.valor)) AS variance_brl
FROM bronze.parcelamentos p
LEFT JOIN bronze.transacoes t ON t.id_parcelamento = p.id
GROUP BY 1, 2
HAVING ABS(p.valor_total - COALESCE(ABS(SUM(t.valor)), 0)) > 0.01;
```

## 3. Root Cause Analysis (5 Whys)
1. **Symptom:** Parent and child totals do not reconcile.
2. **Immediate Cause:** `parcelamentos.valor_total` was updated without recalculating child installment rows.
3. **Systemic Root Cause:** Missing transactional boundary / missing dbt singular test in CI/CD.

## 4. Resolution & Regression Verification
- **Fix Applied:** Quarantine offending rows in Silver; patch upstream calculation; add singular dbt test `assert_installment_totals_reconcile.sql`.
- **Retest Evidence:** Re-ran `run_sql_reconciliation.py` and `dbt build` → `0` failed rows.
- **Status:** `Open` | `In Progress` | `Retesting` | `Closed`
