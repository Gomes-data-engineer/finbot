"""
FinBot QA SQL Reconciliation Runner
-----------------------------------
Executes all 9 SQL reconciliation checks across the 6 Data Quality dimensions,
logs results into `meta.dq_test_results`, and outputs a structured JSON summary.
"""

from __future__ import annotations

import argparse
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

import duckdb

SQL_DIR = Path(__file__).resolve().parent
DATA_PLATFORM_DIR = SQL_DIR.parent.parent
DEFAULT_DB = DATA_PLATFORM_DIR / "warehouse_qa.duckdb"

CHECKS = [
    ("01a_exact_pk_duplicates.sql", "uniqueness", "bronze.transacoes", "CRITICAL"),
    ("01b_natural_key_duplicates.sql", "uniqueness", "bronze.transacoes", "CRITICAL"),
    ("02_completeness_checks.sql", "completeness", "bronze.transacoes", "CRITICAL"),
    ("03a_accuracy_installments.sql", "accuracy", "bronze.parcelamentos", "CRITICAL"),
    ("03b_accuracy_invoices.sql", "accuracy", "bronze.faturas", "CRITICAL"),
    ("04_consistency_orphan_fks.sql", "consistency", "bronze.transacoes", "CRITICAL"),
    ("05a_validity_domain_rules.sql", "validity", "bronze.cartoes+transacoes", "CRITICAL"),
    ("05b_validity_gemini_drift.sql", "validity", "bronze.raw_gemini_payloads", "CRITICAL"),
    ("06_timeliness_sla_checks.sql", "timeliness", "bronze.transacoes", "WARNING"),
]


def run_suite(db_path: Path, label: str = "defects_injected") -> dict:
    con = duckdb.connect(str(db_path))
    run_id = f"sql_recon_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    executed_at = datetime.now(timezone.utc).isoformat()

    results = []
    total_failed_rows = 0
    critical_failures = 0

    for filename, dimension, table_name, severity in CHECKS:
        sql_text = (SQL_DIR / filename).read_text(encoding="utf-8")
        df = con.execute(sql_text).fetchdf()
        failed_rows = len(df)
        total_failed_rows += failed_rows

        if failed_rows == 0:
            status = "PASS"
        elif severity == "WARNING":
            status = "WARN"
        else:
            status = "FAIL"
            critical_failures += 1

        base_table = table_name.split("+")[0]
        total_rows = int(con.execute(f"SELECT COUNT(*) FROM {base_table};").fetchone()[0])

        details = f"{failed_rows} failing rows detected (severity={severity})"
        con.execute(
            """
            INSERT INTO meta.dq_test_results
            (run_id, executed_at, layer, dq_dimension, test_name, table_name, status, failed_rows, total_rows, details)
            VALUES (?, ?, 'bronze', ?, ?, ?, ?, ?, ?, ?);
            """,
            [run_id, executed_at, dimension, filename, table_name, status, failed_rows, total_rows, details],
        )

        results.append({
            "test_name": filename,
            "dq_dimension": dimension,
            "table_name": table_name,
            "severity": severity,
            "status": status,
            "failed_rows": failed_rows,
            "total_rows": total_rows,
            "sample_records": df.head(3).astype(str).to_dict(orient="records"),
        })

    con.close()

    by_dimension: dict[str, int] = {}
    for r in results:
        by_dimension[r["dq_dimension"]] = by_dimension.get(r["dq_dimension"], 0) + r["failed_rows"]

    summary = {
        "run_id": run_id,
        "executed_at": executed_at,
        "dataset_label": label,
        "checks_executed": len(results),
        "checks_passed": sum(1 for r in results if r["status"] == "PASS"),
        "checks_failed": sum(1 for r in results if r["status"] == "FAIL"),
        "checks_warn": sum(1 for r in results if r["status"] == "WARN"),
        "critical_failures": critical_failures,
        "total_defects_detected": total_failed_rows,
        "defects_by_dimension": by_dimension,
        "results": results,
    }
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run FinBot SQL Reconciliation Suite.")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB)
    parser.add_argument("--label", default="defects_injected")
    args = parser.parse_args()

    summary = run_suite(args.db_path, label=args.label)
    print(f"\n=== SQL Reconciliation Run ({summary['dataset_label']}) | run_id={summary['run_id']} ===")
    for r in summary["results"]:
        print(f"  [{r['status']:4s}] {r['dq_dimension']:13s} | {r['test_name']:35s} | failed_rows={r['failed_rows']}")
    print(f"Total defects detected: {summary['total_defects_detected']} | By dimension: {summary['defects_by_dimension']}")

    out_path = SQL_DIR / f"last_recon_{args.label}.json"
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
