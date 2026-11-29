# FinBot Data Quality Test Plan

**Version:** 1.0  
**Owner:** Data Quality Engineering  
**Scope:** End-to-end validation of the FinBot Medallion Data Platform (`OLTP → Bronze → Silver → Gold → BI/UI`)

---

## 1. Objectives
1. Guarantee **accuracy, completeness, consistency, uniqueness, validity, and timeliness** across all analytical tables.
2. Establish **repeatable, automated release gates** that block deployments when critical data defects occur.
3. Provide **auditable evidence** (`meta.dq_test_results`) and reproducible SQL queries for every defect discovered.

## 2. Test Environments & Data Privacy
| Environment | Engine | Data Source | PII Policy |
|---|---|---|---|
| **Local Dev/QA** | DuckDB (`warehouse_qa.duckdb`) | Deterministic Synthetic (`seed=42`) | 100% Masked (SHA-256) |
| **Integration QA** | Docker Postgres (`5433` OLTP / `5434` WH) | Deterministic Synthetic + Fault Injection | 100% Masked (SHA-256) |
| **CI/CD Gate** | GitHub Actions / Azure DevOps | Ephemeral Synthetic Clean + Chaos Runs | Zero real user data |

## 3. Data Quality Dimensions & Severity Matrix

| Dimension | Definition | Example FinBot Rule | Severity | Release Gate |
|---|---|---|---|---|
| **Uniqueness** | No duplicate PKs or duplicate business events | No duplicate `transacoes.id` or double-tapped Telegram events | `CRITICAL` | Blocks Merge |
| **Completeness** | Required business attributes are non-null & non-blank | `id_categoria IS NOT NULL` and `TRIM(descricao) <> ''` | `CRITICAL` | Blocks Merge |
| **Accuracy** | Aggregated totals match underlying line items | `parcelamentos.valor_total = ABS(SUM(child.valor))` and `faturas.valor_total = ABS(SUM(credit_tx.valor))` | `CRITICAL` | Blocks Merge |
| **Consistency** | Referential integrity holds across tables | Every `transacoes.id_fatura` exists in `faturas.id` | `CRITICAL` | Blocks Merge |
| **Validity** | Values respect domain bounds & JSON data contracts | `cartoes.limite > 0`, `data_competencia <= CURRENT_DATE + 1 year`, Gemini JSON conforms to `v1.0` | `CRITICAL` | Blocks Merge |
| **Timeliness** | Data arrives within SLA window | `data_registro - data_competencia <= 15 days`; source freshness < 24h | `WARNING` | Alerts Team |

## 4. Test Execution Strategy
1. **Positive Baseline Test (`clean` dataset):** Every SQL reconciliation check and dbt test MUST return `0` failed rows (`100% PASS`).
2. **Negative / Chaos Verification (`defects_injected` dataset):** The QA suite MUST detect all `23` injected defects across all 6 dimensions (`0` false negatives).
3. **Regression Testing:** Legacy SQL monthly cashflow output MUST match the Gold mart (`gold.mart_monthly_cashflow`) with `0.00` variance.

## 5. Entry & Exit Criteria
- **Entry:** Bronze ingestion completed with `status = 'success'` in `meta.ingestion_state`.
- **Exit (Release Ready):** `0` `CRITICAL` test failures in `meta.dq_test_results`, `dbt build` green, and `pytest` validation report archived.
