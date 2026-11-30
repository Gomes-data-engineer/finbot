"""
FinBot Automated Data Quality Regression Suite (pytest + pandas + duckdb)
-------------------------------------------------------------------------
Executes end-to-end automated QA assertions across Bronze, Silver, Gold,
SCD2 Snapshots, Data Contracts, and Legacy-vs-Gold Report Reconciliation.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pytest

from validators import reconcile_legacy_vs_gold_cashflow, validate_gemini_contract

DATA_PLATFORM_DIR = Path(__file__).resolve().parents[2]
DB_PATH = DATA_PLATFORM_DIR / "warehouse_qa.duckdb"
CONTRACT_PATH = DATA_PLATFORM_DIR / "qa" / "docs" / "DATA_CONTRACT_GEMINI.yaml"


@pytest.fixture(scope="module")
def wh_con():
    assert DB_PATH.exists(), f"Warehouse DB missing at {DB_PATH}. Run ingest_to_bronze.py and dbt build first."
    con = duckdb.connect(str(DB_PATH), read_only=True)
    yield con
    con.close()


def test_01_bronze_ingestion_completeness(wh_con):
    """Every expected source must be logged as 'success' and its Bronze table must hold data.

    Note: `rows_ingested` is rows loaded by the LAST run. With incremental loading a rerun
    correctly loads 0, so emptiness is checked on the Bronze tables themselves.
    """
    expected = {"usuarios", "categorias", "contas", "cartoes", "faturas", "parcelamentos", "transacoes",
                "dividas", "metas", "insights_ia", "notificacoes", "raw_gemini_payloads"}
    df = wh_con.execute("SELECT source_table, status FROM meta.ingestion_state;").fetchdf()
    missing = expected - set(df["source_table"])
    assert not missing, f"Sources never ingested: {sorted(missing)}"
    assert (df["status"] == "success").all(), "One or more Bronze tables failed ingestion"
    for table in expected:
        n = wh_con.execute(f"SELECT COUNT(*) FROM bronze.{table};").fetchone()[0]
        assert n > 0, f"Empty Bronze table: bronze.{table}"


def test_02_bronze_to_silver_row_conservation(wh_con):
    """Row Conservation Law: COUNT(bronze.transacoes) == COUNT(silver.stg) + COUNT(silver.quarantine)."""
    bronze_cnt = wh_con.execute("SELECT COUNT(*) FROM bronze.transacoes;").fetchone()[0]
    clean_cnt = wh_con.execute("SELECT COUNT(*) FROM silver.stg_transactions;").fetchone()[0]
    quarantine_cnt = wh_con.execute("SELECT COUNT(*) FROM silver.quarantine_transactions;").fetchone()[0]
    assert bronze_cnt == clean_cnt + quarantine_cnt, (
        f"Row conservation violated! bronze={bronze_cnt}, clean={clean_cnt}, quarantine={quarantine_cnt}"
    )


def test_03_gemini_json_contract_drift_detection(wh_con):
    """Contract validator must parse all Gemini payloads and flag exact schema drift rows."""
    report = validate_gemini_contract(wh_con, CONTRACT_PATH)
    assert report["total_payloads"] > 0
    # Verify our Python contract validator matches dbt's silver.stg_gemini_events drift count
    dbt_drift_cnt = wh_con.execute(
        "SELECT COUNT(*) FROM silver.stg_gemini_events WHERE is_schema_drift = TRUE;"
    ).fetchone()[0]
    assert report["drifted_payloads"] == dbt_drift_cnt, (
        f"Contract mismatch: python={report['drifted_payloads']} vs dbt={dbt_drift_cnt}"
    )


def test_04_legacy_vs_gold_monthly_cashflow_reconciliation(wh_con):
    """Legacy SQL report vs. Gold Mart must reconcile with 0 unmatched keys and 0.00 BRL variance."""
    recon = reconcile_legacy_vs_gold_cashflow(wh_con)
    assert recon["status"] == "PASS", f"Reconciliation failed: {recon}"
    assert recon["unmatched_keys"] == 0
    assert recon["value_mismatches"] == 0
    assert recon["max_net_diff_brl"] == 0.0


def test_05_gold_fact_integrity_and_domain_bounds(wh_con):
    """Gold fact table must have 0 duplicate PKs, 0 null categories, and 0 future dates > 2027."""
    dups = wh_con.execute(
        "SELECT COUNT(*) FROM (SELECT transaction_id FROM gold.fct_transactions GROUP BY 1 HAVING COUNT(*) > 1);"
    ).fetchone()[0]
    null_cats = wh_con.execute(
        "SELECT COUNT(*) FROM gold.fct_transactions WHERE category_id IS NULL OR category_name IS NULL;"
    ).fetchone()[0]
    future_rows = wh_con.execute(
        "SELECT COUNT(*) FROM gold.fct_transactions WHERE competence_date > DATE '2027-12-31';"
    ).fetchone()[0]
    assert dups == 0
    assert null_cats == 0
    assert future_rows == 0


def test_06_quarantine_auditability(wh_con):
    """Every quarantined row must have a clear, non-null quarantine_reason for RCA."""
    null_reasons = wh_con.execute(
        "SELECT COUNT(*) FROM silver.quarantine_transactions WHERE quarantine_reason IS NULL OR TRIM(quarantine_reason) = '';"
    ).fetchone()[0]
    assert null_reasons == 0


def test_07_scd2_snapshots_exist_and_valid(wh_con):
    """SCD Type 2 snapshots on cards and goals must contain active records with dbt_valid_from."""
    for snap in ("silver.snap_cards", "silver.snap_goals"):
        cnt = wh_con.execute(f"SELECT COUNT(*) FROM {snap} WHERE dbt_valid_from IS NOT NULL;").fetchone()[0]
        assert cnt > 0, f"Snapshot {snap} has no valid SCD2 records"


def test_08_dq_scorecard_observability(wh_con):
    """Gold DQ Scorecard must track all 6 enterprise Data Quality dimensions."""
    dims = set(
        r[0] for r in wh_con.execute("SELECT DISTINCT dq_dimension FROM gold.mart_dq_scorecard;").fetchall()
    )
    expected = {"uniqueness", "completeness", "accuracy", "consistency", "validity", "timeliness"}
    assert expected.issubset(dims), f"Missing DQ dimensions in scorecard: {expected - dims}"
