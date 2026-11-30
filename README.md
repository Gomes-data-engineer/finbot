# FinBot — Personal Finance App + Analytics Data Platform

> **Personal portfolio project.** A transactional personal-finance app (Telegram bot + Gemini AI + Postgres/Supabase + FastAPI/Streamlit/Next.js) feeding a separate **analytics data platform**: incremental Python ingestion (app + Banco Central API) → **Bronze / Silver / Gold (Medallion)** in **dbt Core** → BI, orchestrated daily by **Apache Airflow 3**, with data quality tests at every layer enforced in CI.

> **Privacy:** no real personal or financial data lives in this repository. Every pipeline runs on **deterministic synthetic data** (`seed=42`), with PII masked.

---

## Why this project exists

Apps store data in a shape that's good for *writing* (one row per action, normalized tables, values overwritten in place). Analysts need data in a shape that's good for *reading* (history kept, business rules applied, one trusted number per metric). This repo shows that gap being closed end to end:

1. **Separate OLTP from analytics.** The app keeps its own database; analytics runs in its own warehouse, so dashboards never slow down or break the app.
2. **Layered modelling (Medallion).** Bronze keeps raw copies, Silver cleans and types them, Gold holds business-ready facts, dimensions and marts.
3. **Data quality as code.** Bad records are quarantined instead of silently dropped, and every layer is tested; CI blocks a merge when a critical test fails.
4. **History of changing data.** Card limits and goals change over time; dbt snapshots (SCD Type 2) keep every version.
5. **Incremental by default.** Event tables load by watermark and the main fact table updates incrementally, with tests proving the incremental result equals a full rebuild.
6. **Engine-portable.** The same ingestion code and dbt project run on DuckDB and on Postgres; CI builds both.
7. **Orchestrated and observable.** An Airflow 3 DAG runs the chain daily with retries, timeouts and backfills, and sends a Telegram alert (via the app's own bot) when a task fails.
8. **Enriched with public data.** Monthly IPCA inflation from the Banco Central restates past spending in today's money.

📚 **dbt docs (models, columns, tests, lineage graph):** https://gomes-data-engineer.github.io/finbot/

---

## Architecture

```mermaid
flowchart LR
    A["Synthetic app data<br/>(OLTP tables + Gemini JSON)"] --> B["Python ingestion<br/>(watermark incremental + snapshots)"]
    BCB["Banco Central API<br/>(IPCA, SGS 433)"] --> B
    B --> C["BRONZE<br/>raw, immutable"]
    C --> V["Validation (dbt)<br/>one verdict per row"]
    V --> E["SILVER (dbt)<br/>typed, deduplicated,<br/>SCD2 snapshots"]
    V --> Q["Quarantine (dbt)<br/>rejected rows + reason"]
    E --> F["GOLD (dbt)<br/>facts, dimensions, marts<br/>(enforced contract)"]
    F --> BI["Dashboard / BI"]
    C -. checked by .-> R["SQL reconciliation<br/>(9 queries)"]
    F -. checked by .-> P["pytest + Playwright<br/>+ PySpark"]
    P --> CI["GitHub Actions gate"]
    AF(["Airflow 3 DAG: daily, retries,<br/>backfill, Telegram alerts"]) -. orchestrates .-> B
```

| Layer | What it holds | Example |
|---|---|---|
| **Bronze** | Exact copy of the source, all columns as text, + `_ingested_at`, `_source`, `_batch_id` | `bronze.transacoes`, `bronze.raw_gemini_payloads` (JSON) |
| **Silver** | Typed, deduplicated, English column names, invalid rows split out | `stg_transactions`, `quarantine_transactions`, `snap_cards` |
| **Gold** | Star schema + marts for BI, with a dbt model contract | `fct_transactions` (incremental), `fct_installments`, `dim_date`, `mart_budget_vs_actual`, `mart_real_spending` |

Source tables are named in Portuguese (the app's language); from Silver onward everything is in English. The mapping is in [`SOURCE_TO_TARGET_MAPPING.md`](data-platform/qa/docs/SOURCE_TO_TARGET_MAPPING.md).

---

## Verified results

Every number below is reproduced by CI on each push.

| Area | Tooling | Result |
|---|---|---|
| Synthetic data | Faker, fixed seed | 874 clean rows; 887 rows in the "defects" variant with **23 planted defects** across 6 quality dimensions |
| SQL reconciliation | 9 SQL queries (window functions, anti-joins, JSON checks) | Finds **23/23** planted defects, **0** false positives on clean data |
| dbt | 21 models, 2 snapshots, 84 tests, source freshness | **107/107 `dbt build` pass on DuckDB _and_ Postgres 15**; row conservation `578 Bronze = 565 Silver + 13 Quarantine` |
| Incremental loading | Watermark ingestion + incremental `fct_transactions` | Day 1 loads 400 transactions, day 2 adds 178, a rerun adds **0**; 2 incremental loads == 1 full load (tested) |
| Python tests | pytest + pandas + YAML data contract | **19/19 pass** (regression, contract, incremental properties, API retries/validation); legacy SQL vs Gold cashflow differs by **0.00 BRL** |
| Orchestration | Airflow 3.3 | DAG integrity + alert tests pass; `airflow dags test` runs the **whole DAG end to end** in CI |
| Enrichment | Banco Central SGS 433 (IPCA) | Spending restated in Nov-2026 reais (e.g. June: R$ 25,253.75 → R$ 25,432.69); unpublished months flagged `is_ipca_estimated` |
| UI test | Playwright | Reads KPIs from the rendered dashboard and matches them to Gold SQL |
| Spark | Parquet export + PySpark validator | Runs in CI on **local Spark**. Not run on a Databricks cluster; the code is portable but that is untested |

---

## Repository layout

```text
finbot/
├── apps/, services/, packages/        # The app: Telegram bot, FastAPI, Celery workers, Next.js, OLTP schema
├── .github/workflows/                 # CI quality gate
└── data-platform/
    ├── seed/                          # Synthetic data generator (clean + planted defects)
    ├── ingestion/                     # App + Banco Central loaders into Bronze (DuckDB or Postgres)
    ├── airflow/                       # Airflow 3 DAG, Telegram alerts, DAG tests, Dockerfile
    ├── dbt/                           # Silver + Gold models, snapshots, tests
    ├── qa/                            # Data contract, SQL reconciliation, pytest, Playwright, PySpark
    ├── docker-compose.data.yml        # Optional Postgres OLTP (5433) + warehouse (5434)
    ├── docker-compose.airflow.yml     # Airflow 3 standalone with the DAG mounted
    └── presentations/                 # Learning guide + phase walkthrough decks (open index.html)
```

---

## Run it locally

```bash
python -m venv data-platform/.venv
# Windows: .\data-platform\.venv\Scripts\Activate.ps1   |   Linux/Mac: source data-platform/.venv/bin/activate
pip install -r data-platform/requirements.txt

# 1. Synthetic data (clean + with planted defects)
python data-platform/seed/generate_synthetic_data.py --seed 42
python data-platform/seed/generate_synthetic_data.py --seed 42 --inject-defects

# 2. Day 1: load the source as it was on 30 Sep, build everything
python data-platform/ingestion/ingest_to_bronze.py --strategy full --source-as-of 2026-09-30T23:59:59
python data-platform/ingestion/ingest_bcb.py            # live API; add --offline to use the committed snapshot
cd data-platform/dbt && dbt build --profiles-dir . --full-refresh && cd ../..

# 3. Day 2: incremental load, SQL reconciliation, incremental dbt build
python data-platform/ingestion/ingest_to_bronze.py
python data-platform/qa/sql_reconciliation/run_sql_reconciliation.py --label defects_injected
cd data-platform/dbt && dbt source freshness --profiles-dir . && dbt build --profiles-dir . && cd ../..

# 4. Python and UI tests
pytest data-platform/qa/python_framework -v
pytest data-platform/qa/playwright_e2e/test_gold_dashboard_ui.py -v

# 5. Optional: Parquet export + PySpark validation (needs Java 17)
python data-platform/qa/pyspark_validation/export_lakehouse_parquet.py
python data-platform/qa/pyspark_validation/validate_lakehouse_pyspark.py
```

**Postgres instead of DuckDB:** `docker compose -f data-platform/docker-compose.data.yml up -d warehouse-qa`, then add `--engine postgres` to the ingestion commands and `--target postgres` to the dbt commands.

**With Airflow (Docker):** `docker compose -f data-platform/docker-compose.airflow.yml up --build`, open http://localhost:8080 and trigger `finbot_daily`. Set `FINBOT_ALERT_TELEGRAM_TOKEN` / `FINBOT_ALERT_TELEGRAM_CHAT_ID` to receive failure alerts. Backfill: `airflow backfill create --dag-id finbot_daily --from-date 2026-11-01 --to-date 2026-11-07`.

**Known limitation:** the app's tables have no `updated_at` column, so incremental ingestion picks up *new* transactions but not *edits* or *deletes* to old ones. Mutable tables (cards, goals) are reloaded in full each run and their history is kept by dbt snapshots. Real CDC would need `updated_at` in the app or a log-based tool.

---

## Roadmap

- [x] Medallion warehouse in dbt with tests, snapshots and quarantine
- [x] CI gate (dbt, pytest, Playwright, PySpark)
- [x] Incremental loading (watermark-based ingestion + incremental `fct_transactions`)
- [x] More Gold models: installments fact, date dimension, budget vs. actual
- [x] Postgres as a second dbt target, tested in CI
- [x] Published `dbt docs` (GitHub Pages)
- [x] Airflow DAG: daily schedule, retries, backfill, Telegram failure alert
- [x] Enrichment with Banco Central public data (IPCA inflation) → inflation-adjusted spending
