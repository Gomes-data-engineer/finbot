# FinBot — Personal Finance App & Medallion Data Quality Engineering Platform

> **Personal Portfolio Project** combining a transactional personal-finance application (Telegram + Gemini AI + PostgreSQL/Supabase + FastAPI/Streamlit/Next.js) with an end-to-end **Medallion Analytics & Data Quality Engineering Platform** (`Bronze → Silver → Gold`, `dbt Core`, `SQL Reconciliation`, `pytest/Pandas`, `Playwright E2E`, `PySpark/Parquet`, and `CI/CD Quality Gates`).

> **Privacy Note:** Zero real personal or financial data is stored in this repository. All analytics and QA pipelines run against **deterministic, PII-masked synthetic data** (`seed=42`).

---

## Architecture Overview

```mermaid
flowchart LR
    A["Synthetic OLTP &amp; Gemini AI<br/>(Seed 42 + PII Masking + Chaos Mode)"] --> B["Bronze Ingestion<br/>(Watermarks + Audit Metadata)"]
    B --> C["BRONZE Layer<br/>(Immutable Raw + JSON Payloads)"]
    C --> D["SQL Reconciliation Suite<br/>(9 Queries / 6 DQ Dimensions)"]
    C --> E["SILVER Layer (dbt)<br/>(Deduplicated + SCD2 + Quarantine)"]
    E --> F["GOLD Layer (dbt)<br/>(Enforced Contract + Marts + DQ Scorecard)"]
    F --> G["Python / Pandas / pytest<br/>(Legacy-vs-Gold &amp; YAML Contract)"]
    F --> H["Playwright E2E<br/>(UI KPIs vs. Gold SQL)"]
    F --> I["Parquet Lakehouse<br/>(PySpark Validator, local Spark in CI)"]
    G --> J["CI/CD Release Gate<br/>(GitHub Actions + Azure DevOps)"]
```

---

## Verified Data Quality Metrics

| Layer / Suite | Tooling | Verified Result |
|---|---|---|
| **Synthetic Chaos Lab** | `Faker` + deterministic seed (`42`) | `874` clean rows / `887` chaos rows (**23 controlled defects** across all 6 DQ dimensions, 100% PII-masked) |
| **SQL Reconciliation** | 9 complex SQL queries (window functions, anti-joins, aggregates, JSON drift) | **23/23 recall (100%)** on chaos dataset, **0 false positives** on clean baseline |
| **Medallion + dbt Tests** | `dbt Core` (14 models, 2 SCD2 snapshots, 56 tests, enforced contract, freshness SLAs) | **72/72 `dbt build` PASS**, **2/2 freshness PASS**, **Row Conservation Law** (`578 Bronze = 565 Silver + 13 Quarantine`) |
| **Python QA Framework** | `pytest` + `pandas` + YAML Data Contract | **8/8 `pytest` PASS**, `0.00 BRL` variance on Legacy-vs-Gold cashflow reconciliation |
| **E2E UI-to-Gold QA** | `Playwright` (headless Chromium/Edge) | **1/1 PASS** — scrapes rendered BI KPIs and reconciles against live `gold.*` SQL |
| **Lakehouse Export** | Parquet (`bronze/`, `silver/`, `gold/`) + PySpark validator | **14 Parquet tables** exported; PySpark validator (`exceptAll`, window functions) runs in CI on local Spark. *Not run on a Databricks cluster — the code is portable, but that has not been tested.* |
| **CI/CD Quality Gates** | GitHub Actions + Azure DevOps YAML mirror | Blocks merges automatically on critical dbt/pytest failures |

---

## Repository Structure

```text
finbot/
├── .github/workflows/data-quality-ci.yml    # Automated GitHub Actions CI Quality Gate
├── data-platform/                           # Medallion Data Engineering & QA Platform
│   ├── docker-compose.data.yml              # Isolated QA OLTP (5433) + Warehouse (5434) Postgres
│   ├── seed/generate_synthetic_data.py      # Deterministic generator (clean + --inject-defects + PII mask)
│   ├── ingestion/ingest_to_bronze.py        # Dual-engine (DuckDB / Postgres) watermark Bronze loader
│   ├── dbt/                                 # dbt Medallion project (Silver, Gold, Quarantine, SCD2, 56 tests)
│   ├── qa/
│   │   ├── docs/                            # Test Plan, STTM, RCA Template, Gemini YAML Data Contract
│   │   ├── sql_reconciliation/              # 9 SQL reconciliation queries + runner
│   │   ├── python_framework/                # Reusable Pandas/YAML validators + pytest regression suite
│   │   ├── playwright_e2e/                  # Gold BI Dashboard + Playwright UI-to-Gold E2E test
│   │   └── pyspark_validation/              # Parquet lakehouse exporter + Databricks PySpark validator
│   ├── ci/azure-pipelines.yml               # Enterprise Azure DevOps CI/CD mirror template
│   └── presentations/                       # 5 interactive HTML phase walkthrough decks (charts + flowcharts)
├── apps/                                    # Telegram Bot + Next.js Web UI
├── services/                                # FastAPI Gateway + Celery Workers
└── packages/database/schema_v2.sql          # Relational OLTP schema
```

---

## Interactive Phase Walkthroughs (HTML Decks)

Open any of these self-contained HTML decks in a browser to explore the flowcharts, live telemetry charts, and engineering decisions for each phase:

1. `data-platform/presentations/phase1_qa_environment_and_bronze.html` — QA Lab, Synthetic Chaos & Bronze Layer
2. `data-platform/presentations/phase2_qa_governance_and_sql_reconciliation.html` — Governance Docs & 100% SQL Reconciliation
3. `data-platform/presentations/phase3_dbt_medallion_and_automated_tests.html` — dbt Medallion, Quarantine Pattern & 72/72 Build
4. `data-platform/presentations/phase4_python_framework_and_cicd_gate.html` — Python/Pandas/pytest Framework & CI/CD Gates
5. `data-platform/presentations/phase5_pyspark_playwright_and_showcase.html` — PySpark Lakehouse & Playwright E2E UI-to-Gold QA

---

## Quickstart: Run the Full Data Quality Pipeline Locally

```bash
# 1. Create virtual environment & install dependencies
python -m venv data-platform/.venv
# Windows PowerShell: .\data-platform\.venv\Scripts\Activate.ps1
# Linux/Mac:          source data-platform/.venv/bin/activate
pip install -r data-platform/requirements.txt

# 2. Generate synthetic datasets (clean baseline + 23-defect chaos suite)
python data-platform/seed/generate_synthetic_data.py --seed 42
python data-platform/seed/generate_synthetic_data.py --seed 42 --inject-defects

# 3. Load Bronze layer & run 9-query SQL reconciliation
python data-platform/ingestion/ingest_to_bronze.py --mode defects_injected --engine duckdb
python data-platform/qa/sql_reconciliation/run_sql_reconciliation.py --label defects_injected

# 4. Run dbt Source Freshness & full Medallion build (72 nodes)
cd data-platform/dbt
dbt source freshness --profiles-dir .
dbt build --profiles-dir .
cd ../..

# 5. Run Python/Pandas regression suite + Playwright E2E UI-to-Gold test
pytest data-platform/qa/python_framework/test_data_quality_suite.py -v
pytest data-platform/qa/playwright_e2e/test_gold_dashboard_ui.py -v

# 6. Export Medallion Parquet lakehouse (for PySpark / Databricks validation)
python data-platform/qa/pyspark_validation/export_lakehouse_parquet.py
```

*(Optional Docker mode: start isolated OLTP + Warehouse Postgres containers via `docker compose -f data-platform/docker-compose.data.yml up -d` and pass `--engine postgres` to `ingest_to_bronze.py`.)*
