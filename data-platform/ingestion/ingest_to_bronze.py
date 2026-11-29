"""
FinBot QA Bronze Ingestion Pipeline (Idempotent + Watermark State)
------------------------------------------------------------------
Loads synthetic OLTP & Gemini JSON datasets into the Warehouse `bronze` schema,
adding standard audit metadata columns:
  - _ingested_at (UTC timestamp)
  - _source      (source system identifier)
  - _batch_id    (batch execution identifier)
  - _dataset_mode (clean | defects_injected)

Supports two engines:
  - `--engine duckdb`   : Zero-Docker local QA warehouse (`data-platform/warehouse_qa.duckdb`)
  - `--engine postgres` : Docker QA warehouse (`localhost:5434`, via `docker-compose.data.yml`)

Updates `meta.ingestion_state` with watermark & row-count telemetry for observability.
"""

from __future__ import annotations

import argparse
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

DATA_PLATFORM_DIR = Path(__file__).resolve().parent.parent
SEED_OUTPUT_DIR = DATA_PLATFORM_DIR / "seed" / "output"
DEFAULT_DUCKDB_PATH = DATA_PLATFORM_DIR / "warehouse_qa.duckdb"

TABLES = [
    "usuarios",
    "categorias",
    "contas",
    "cartoes",
    "faturas",
    "parcelamentos",
    "transacoes",
    "dividas",
    "metas",
    "insights_ia",
    "notificacoes",
    "raw_gemini_payloads",
]

WATERMARK_COLUMNS = {
    "usuarios": "data_criacao",
    "transacoes": "data_registro",
    "insights_ia": "criado_em",
    "notificacoes": "data_envio",
    "raw_gemini_payloads": "created_at",
}


def init_duckdb_schemas(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("CREATE SCHEMA IF NOT EXISTS bronze;")
    con.execute("CREATE SCHEMA IF NOT EXISTS silver;")
    con.execute("CREATE SCHEMA IF NOT EXISTS gold;")
    con.execute("CREATE SCHEMA IF NOT EXISTS meta;")
    con.execute("""
        CREATE TABLE IF NOT EXISTS meta.ingestion_state (
            source_table VARCHAR PRIMARY KEY,
            last_watermark VARCHAR,
            last_batch_id VARCHAR NOT NULL,
            rows_ingested INTEGER NOT NULL,
            status VARCHAR NOT NULL,
            updated_at VARCHAR NOT NULL
        );
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS meta.dq_test_results (
            run_id VARCHAR NOT NULL,
            executed_at VARCHAR NOT NULL,
            layer VARCHAR NOT NULL,
            dq_dimension VARCHAR NOT NULL,
            test_name VARCHAR NOT NULL,
            table_name VARCHAR NOT NULL,
            status VARCHAR NOT NULL,
            failed_rows INTEGER NOT NULL,
            total_rows INTEGER NOT NULL,
            details VARCHAR
        );
    """)


def extract_watermark(df: pd.DataFrame, table_name: str, fallback_ts: str) -> str:
    col = WATERMARK_COLUMNS.get(table_name)
    if col and col in df.columns and not df[col].dropna().empty:
        return str(df[col].dropna().max())
    return fallback_ts


def ingest_duckdb(mode: str, db_path: Path) -> dict[str, Any]:
    source_dir = SEED_OUTPUT_DIR / mode
    if not source_dir.exists():
        raise FileNotFoundError(f"Seed directory not found: {source_dir}. Run generate_synthetic_data.py first.")

    batch_id = f"batch_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    ingested_at = datetime.now(timezone.utc).isoformat()

    con = duckdb.connect(str(db_path))
    init_duckdb_schemas(con)

    summary_rows = []
    for table in TABLES:
        csv_path = source_dir / f"{table}.csv"
        if not csv_path.exists():
            continue

        df = pd.read_csv(csv_path, keep_default_na=True)
        source_name = "finbot_telegram_gemini" if table == "raw_gemini_payloads" else "finbot_oltp_qa"

        df["_ingested_at"] = ingested_at
        df["_source"] = source_name
        df["_batch_id"] = batch_id
        df["_dataset_mode"] = mode

        # Idempotent full-refresh into Bronze for QA repeatability
        con.register("tmp_df", df)
        con.execute(f"CREATE OR REPLACE TABLE bronze.{table} AS SELECT * FROM tmp_df;")
        con.unregister("tmp_df")

        wm = extract_watermark(df, table, ingested_at)
        con.execute("DELETE FROM meta.ingestion_state WHERE source_table = ?;", [table])
        con.execute(
            """
            INSERT INTO meta.ingestion_state
            (source_table, last_watermark, last_batch_id, rows_ingested, status, updated_at)
            VALUES (?, ?, ?, ?, 'success', ?);
            """,
            [table, wm, batch_id, len(df), ingested_at],
        )

        summary_rows.append({
            "table": f"bronze.{table}",
            "source": source_name,
            "rows_ingested": len(df),
            "watermark": wm,
            "status": "success",
        })

    con.close()

    result = {
        "engine": "duckdb",
        "database": str(db_path),
        "mode": mode,
        "batch_id": batch_id,
        "ingested_at": ingested_at,
        "tables_loaded": len(summary_rows),
        "total_rows_ingested": sum(r["rows_ingested"] for r in summary_rows),
        "details": summary_rows,
    }
    return result


def ingest_postgres(mode: str) -> dict[str, Any]:
    import psycopg

    source_dir = SEED_OUTPUT_DIR / mode
    if not source_dir.exists():
        raise FileNotFoundError(f"Seed directory not found: {source_dir}. Run generate_synthetic_data.py first.")

    dsn = os.getenv(
        "QA_WH_DSN",
        "postgresql://finbot_wh:finbot_wh_qa@localhost:5434/finbot_warehouse_qa",
    )
    batch_id = f"batch_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    ingested_at = datetime.now(timezone.utc).isoformat()

    summary_rows = []
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            for table in TABLES:
                csv_path = source_dir / f"{table}.csv"
                if not csv_path.exists():
                    continue
                df = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
                source_name = "finbot_telegram_gemini" if table == "raw_gemini_payloads" else "finbot_oltp_qa"
                df["_ingested_at"] = ingested_at
                df["_source"] = source_name
                df["_batch_id"] = batch_id
                df["_dataset_mode"] = mode

                cols = list(df.columns)
                col_defs = ", ".join(f'"{c}" TEXT' for c in cols)
                cur.execute(f'DROP TABLE IF EXISTS bronze."{table}";')
                cur.execute(f'CREATE TABLE bronze."{table}" ({col_defs});')

                placeholders = ", ".join(["%s"] * len(cols))
                col_list = ", ".join(f'"{c}"' for c in cols)
                insert_sql = f'INSERT INTO bronze."{table}" ({col_list}) VALUES ({placeholders});'
                cur.executemany(insert_sql, df.itertuples(index=False, name=None))

                wm = extract_watermark(df, table, ingested_at)
                cur.execute(
                    """
                    INSERT INTO meta.ingestion_state
                        (source_table, last_watermark, last_batch_id, rows_ingested, status, updated_at)
                    VALUES (%s, %s, %s, %s, 'success', %s)
                    ON CONFLICT (source_table) DO UPDATE SET
                        last_watermark = EXCLUDED.last_watermark,
                        last_batch_id = EXCLUDED.last_batch_id,
                        rows_ingested = EXCLUDED.rows_ingested,
                        status = EXCLUDED.status,
                        updated_at = EXCLUDED.updated_at;
                    """,
                    (table, wm, batch_id, len(df), ingested_at),
                )
                summary_rows.append({
                    "table": f"bronze.{table}",
                    "source": source_name,
                    "rows_ingested": len(df),
                    "watermark": wm,
                    "status": "success",
                })
        conn.commit()

    return {
        "engine": "postgres",
        "database": dsn.split("@")[-1],
        "mode": mode,
        "batch_id": batch_id,
        "ingested_at": ingested_at,
        "tables_loaded": len(summary_rows),
        "total_rows_ingested": sum(r["rows_ingested"] for r in summary_rows),
        "details": summary_rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest FinBot synthetic datasets into Bronze layer.")
    parser.add_argument("--mode", choices=["clean", "defects_injected"], default="defects_injected")
    parser.add_argument("--engine", choices=["duckdb", "postgres"], default="duckdb")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DUCKDB_PATH)
    args = parser.parse_args()

    if args.engine == "duckdb":
        summary = ingest_duckdb(args.mode, args.db_path)
    else:
        summary = ingest_postgres(args.mode)

    out_file = DATA_PLATFORM_DIR / "ingestion" / f"last_run_{args.mode}.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    print(f"[OK] Bronze ingestion complete ({summary['engine']} | mode={summary['mode']})")
    print(f"     Batch ID: {summary['batch_id']} | Tables: {summary['tables_loaded']} | Rows: {summary['total_rows_ingested']}")
    print(f"     Summary saved to: {out_file}")


if __name__ == "__main__":
    main()
