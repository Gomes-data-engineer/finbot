"""
Export FinBot Medallion Tables (Bronze / Silver / Gold) to Parquet Lakehouse
----------------------------------------------------------------------------
Creates a local Parquet Lakehouse under `data-platform/lakehouse/` mirroring
Azure Data Lake / Databricks Unity Catalog storage layout so PySpark or
Databricks notebooks can validate the exact same datasets.
"""

from __future__ import annotations

from pathlib import Path
import duckdb

DATA_PLATFORM_DIR = Path(__file__).resolve().parents[2]
DB_PATH = DATA_PLATFORM_DIR / "warehouse_qa.duckdb"
LAKEHOUSE_DIR = DATA_PLATFORM_DIR / "lakehouse"

EXPORTS = {
    "bronze": ["transacoes", "faturas", "parcelamentos", "cartoes", "raw_gemini_payloads"],
    "silver": ["stg_transactions", "quarantine_transactions", "stg_gemini_events"],
    "gold": ["dim_users", "dim_categories", "dim_cards", "fct_transactions", "mart_monthly_cashflow", "mart_dq_scorecard"],
}


def export_all() -> dict[str, int]:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    counts: dict[str, int] = {}

    for layer, tables in EXPORTS.items():
        layer_dir = LAKEHOUSE_DIR / layer
        layer_dir.mkdir(parents=True, exist_ok=True)
        for tbl in tables:
            out_file = layer_dir / f"{tbl}.parquet"
            con.execute(f"COPY {layer}.{tbl} TO '{out_file.as_posix()}' (FORMAT PARQUET);")
            cnt = con.execute(f"SELECT COUNT(*) FROM {layer}.{tbl};").fetchone()[0]
            counts[f"{layer}.{tbl}"] = int(cnt)

    con.close()
    return counts


if __name__ == "__main__":
    summary = export_all()
    print(f"[OK] Exported {len(summary)} Parquet tables to {LAKEHOUSE_DIR}")
    for k, v in summary.items():
        print(f"     {k:35s} -> {v} rows")
