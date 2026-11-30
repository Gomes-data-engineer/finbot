"""
finbot_daily: the whole FinBot data platform as one daily Airflow DAG (Airflow 3).

    extract_app_to_bronze ─┐
                           ├─> reconcile_bronze ─> dbt_source_freshness ─> dbt_build
    extract_bcb_ipca ──────┘

Design notes
- Airflow only ORCHESTRATES. The work runs in the data platform's own virtualenv
  (FINBOT_PYTHON / FINBOT_DBT), so Airflow's and dbt's Python dependencies never collide.
- Each run loads the source "as of" its logical date. In Airflow 3, `@daily` uses a
  CronTriggerTimetable: the run with logical date 2026-11-30T00:00 is the one that fires at
  that moment, so it loads everything registered before midnight of the 30th (i.e. up to and
  including 29 Nov). Because the date comes from the run, not the clock, a run for a past
  date reproduces that date, which is what makes backfills work:
      airflow backfill create --dag-id finbot_daily --from-date 2026-11-01 --to-date 2026-11-07
- Retries with exponential backoff absorb flaky network calls (e.g. the Banco Central API).
- Any task failure sends a Telegram alert (finbot_alerts.py).
- catchup=False: enabling the DAG doesn't silently start months of runs. History is filled
  on purpose with the backfill command above.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Param

from finbot_alerts import notify_telegram_on_failure

FINBOT_HOME = os.getenv("FINBOT_HOME", "/opt/finbot/data-platform")
PY = os.getenv("FINBOT_PYTHON", "python")
DBT = os.getenv("FINBOT_DBT", "dbt")
ENGINE = os.getenv("FINBOT_ENGINE", "duckdb")          # duckdb | postgres
DATASET = os.getenv("FINBOT_DATASET", "defects_injected")
BCB_FLAGS = os.getenv("FINBOT_BCB_FLAGS", "")           # "--offline" in CI
DBT_TARGET = "dev" if ENGINE == "duckdb" else "postgres"

default_args = {
    "owner": "data-platform",
    "retries": 2,
    "retry_delay": timedelta(minutes=2),
    "retry_exponential_backoff": True,
    "max_retry_delay": timedelta(minutes=20),
    "execution_timeout": timedelta(minutes=30),
    "on_failure_callback": notify_telegram_on_failure,
}

with DAG(
    dag_id="finbot_daily",
    description="App + Banco Central -> Bronze -> dbt Silver/Gold, with quality gates",
    start_date=datetime(2026, 6, 1),
    schedule="@daily",
    catchup=False,
    max_active_runs=1,                 # runs share one warehouse; never overlap them
    default_args=default_args,
    tags=["finbot", "medallion", "dbt"],
    doc_md=__doc__,
    params={
        # Trigger with {"full_refresh": true} to reset Bronze and rebuild every dbt model.
        "full_refresh": Param(False, type="boolean", description="Reset Bronze + dbt --full-refresh"),
    },
) as dag:

    extract_app_to_bronze = BashOperator(
        task_id="extract_app_to_bronze",
        bash_command=(
            f"cd {FINBOT_HOME} && {PY} ingestion/ingest_to_bronze.py "
            f"--engine {ENGINE} --mode {DATASET} "
            # Scheduled and backfill runs have a logical date; in Airflow 3 a plain manual
            # trigger may not, in which case everything available is loaded.
            "{{ ('--source-as-of ' ~ logical_date.isoformat()) if logical_date else '' }} "
            "{{ '--strategy full' if params.full_refresh else '' }}"
        ),
    )

    extract_bcb_ipca = BashOperator(
        task_id="extract_bcb_ipca",
        bash_command=f"cd {FINBOT_HOME} && {PY} ingestion/ingest_bcb.py --engine {ENGINE} {BCB_FLAGS}",
        retries=4,                     # external API: be more patient
    )

    reconcile_bronze = BashOperator(
        task_id="reconcile_bronze",
        bash_command=f"cd {FINBOT_HOME} && {PY} qa/sql_reconciliation/run_sql_reconciliation.py --label {DATASET}",
    ) if ENGINE == "duckdb" else None  # the reconciliation suite is DuckDB SQL

    dbt_source_freshness = BashOperator(
        task_id="dbt_source_freshness",
        bash_command=f"cd {FINBOT_HOME}/dbt && {DBT} source freshness --profiles-dir . --target {DBT_TARGET}",
    )

    dbt_build = BashOperator(
        task_id="dbt_build",
        bash_command=(
            f"cd {FINBOT_HOME}/dbt && {DBT} build --profiles-dir . --target {DBT_TARGET} "
            "{{ '--full-refresh' if params.full_refresh else '' }}"
        ),
        retries=0,                     # a failing data test won't fix itself; alert immediately
    )

    upstream = [extract_app_to_bronze, extract_bcb_ipca]
    if reconcile_bronze is not None:
        upstream >> reconcile_bronze >> dbt_source_freshness
    else:
        upstream >> dbt_source_freshness
    dbt_source_freshness >> dbt_build
