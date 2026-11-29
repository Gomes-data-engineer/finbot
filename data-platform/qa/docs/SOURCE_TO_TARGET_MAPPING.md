# Source-to-Target Mapping (STTM)

Maps FinBot's transactional OLTP schema (Portuguese) through **Bronze** (immutable raw) into **Silver** (cleaned, deduplicated, English) and **Gold** (star schema & analytics marts).

---

## 1. Entity Mapping Overview

| Source (OLTP / App) | Bronze (Raw Landing) | Silver (Cleaned & Typed) | Gold (Analytics Marts) |
|---|---|---|---|
| `usuarios` | `bronze.usuarios` | `silver.stg_users` | `gold.dim_users` |
| `categorias` | `bronze.categorias` | `silver.stg_categories` | `gold.dim_categories` |
| `cartoes` | `bronze.cartoes` | `silver.stg_cards` + `snapshots.snap_cards` (SCD2) | `gold.dim_cards` |
| `faturas` | `bronze.faturas` | `silver.stg_invoices` | `gold.fct_invoices` |
| `parcelamentos` | `bronze.parcelamentos` | `silver.stg_installment_plans` | `gold.fct_installments` |
| `transacoes` | `bronze.transacoes` | `silver.stg_transactions` (deduplicated & quarantined) | `gold.fct_transactions`, `gold.mart_monthly_cashflow` |
| `metas` | `bronze.metas` | `silver.stg_goals` + `snapshots.snap_goals` (SCD2) | `gold.mart_budget_vs_actual` |
| `raw_gemini_payloads` | `bronze.raw_gemini_payloads` | `silver.stg_gemini_events` (contract-validated) | `gold.mart_dq_scorecard` |

---

## 2. Detailed Field Mapping — Core Fact (`transacoes` → `gold.fct_transactions`)

| Source Column (`bronze.transacoes`) | Target Column (`gold.fct_transactions`) | Target Type | Transformation & DQ Rule |
|---|---|---|---|
| `id` | `transaction_id` | `VARCHAR` (PK) | Cast to string; deduplicated by PK + natural business key (`ROW_NUMBER = 1`). |
| `id_usuario` | `user_id` | `VARCHAR` (FK) | Must exist in `gold.dim_users`. |
| `id_categoria` | `category_id` | `VARCHAR` (FK) | `COALESCE` blocked in QA gate; nulls quarantined in `silver.quarantine_transactions`. |
| `id_fatura` | `invoice_id` | `VARCHAR` (FK, nullable) | When non-null, must exist in `silver.stg_invoices` (orphan FKs quarantined). |
| `id_parcelamento` | `installment_plan_id` | `VARCHAR` (nullable) | Links installment rows to parent plan. |
| `descricao` | `description` | `VARCHAR` | `TRIM(descricao)`; empty strings flagged under Completeness. |
| `valor` | `amount_brl` | `DECIMAL(12,2)` | Signed amount: negative = expense, positive = income. |
| *(derived)* | `transaction_type` | `VARCHAR` | `CASE WHEN valor >= 0 THEN 'income' ELSE 'expense' END` |
| `data_competencia` | `competence_date` | `DATE` | Must be `<= CURRENT_DATE + INTERVAL 365 DAY`. |
| `data_registro` | `registered_at` | `TIMESTAMP` | Used with `data_competencia` to compute `reporting_lag_days`. |
| `_batch_id` | `source_batch_id` | `VARCHAR` | Preserved for end-to-end lineage and RCA traceability. |
