"""
FinBot Bronze ingestion: incremental (watermark) for event tables, snapshot for the rest
------------------------------------------------------------------------------------------
Loads the synthetic OLTP export (CSV per table) and the raw Gemini JSON payloads into the
warehouse `bronze` schema, adding audit columns:
  - _ingested_at  (UTC timestamp of this run)
  - _source       (source system)
  - _batch_id     (one id per run)
  - _dataset_mode (clean | defects_injected)

Two load patterns, chosen per table:

  INCREMENTAL (append-only event tables: transactions, Gemini payloads)
      Read `meta.ingestion_state.last_watermark`, load rows whose watermark column is
      >= that value, skip ids already in Bronze, append, then move the watermark forward.
      `>=` + "skip known ids" (instead of a plain `>`) means rows that share the last
      timestamp but arrived late are not lost, and re-running never duplicates anything.

  SNAPSHOT (small, mutable tables: users, cards, goals, ...)
      Replace the Bronze table with the full current copy on every run. History of these
      tables is kept downstream by dbt snapshots (SCD2), not here.

`--strategy full` drops Bronze state and reloads everything (a "full refresh" / backfill).
`--source-as-of` simulates what the source looked like at an earlier moment, so a demo or
a test can run "yesterday's load" followed by "today's load".

Engines: DuckDB (default, a local file) or Postgres (the docker-compose warehouse).
"""

from __future__ import annotations

import argparse
import json
import os
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

DATA_PLATFORM_DIR = Path(__file__).resolve().parent.parent
SEED_OUTPUT_DIR = DATA_PLATFORM_DIR / "seed" / "output"
DEFAULT_DUCKDB_PATH = DATA_PLATFORM_DIR / "warehouse_qa.duckdb"
DEFAULT_PG_DSN = "postgresql://finbot_wh:finbot_wh_qa@localhost:5434/finbot_warehouse_qa"

TABLES = [
    "usuarios", "categorias", "contas", "cartoes", "faturas", "parcelamentos",
    "transacoes", "dividas", "metas", "insights_ia", "notificacoes", "raw_gemini_payloads",
]

# Append-only event tables -> (primary key, watermark column)
INCREMENTAL_TABLES = {
    "transacoes": ("id", "data_registro"),
    "raw_gemini_payloads": ("payload_id", "created_at"),
}

AUDIT_COLUMNS = ["_ingested_at", "_source", "_batch_id", "_dataset_mode"]


# --------------------------------------------------------------------------------------
# Warehouse adapters: the load logic below is written once against this interface.
# --------------------------------------------------------------------------------------
class Warehouse(ABC):
    engine: str

    @abstractmethod
    def init_schemas(self) -> None: ...

    @abstractmethod
    def table_exists(self, table: str) -> bool: ...

    @abstractmethod
    def replace_table(self, table: str, df: pd.DataFrame) -> None: ...

    @abstractmethod
    def append_rows(self, table: str, df: pd.DataFrame) -> None: ...

    @abstractmethod
    def existing_ids(self, table: str, pk: str) -> set[str]: ...

    @abstractmethod
    def dataset_mode(self, table: str) -> str | None: ...

    @abstractmethod
    def get_watermark(self, table: str) -> str | None: ...

    @abstractmethod
    def save_state(self, table: str, watermark: str | None, batch_id: str, rows: int, at: str) -> None: ...

    @abstractmethod
    def reset_state(self) -> None: ...

    def close(self) -> None:  # pragma: no cover - trivial
        pass


class DuckDBWarehouse(Warehouse):
    engine = "duckdb"

    def __init__(self, path: Path):
        import duckdb
        self.path = path
        self.con = duckdb.connect(str(path))

    def init_schemas(self) -> None:
        for s in ("bronze", "silver", "gold", "meta"):
            self.con.execute(f"CREATE SCHEMA IF NOT EXISTS {s};")
        self.con.execute("""
            CREATE TABLE IF NOT EXISTS meta.ingestion_state (
                source_table VARCHAR PRIMARY KEY,
                last_watermark VARCHAR,
                last_batch_id VARCHAR NOT NULL,
                rows_ingested INTEGER NOT NULL,
                status VARCHAR NOT NULL,
                updated_at VARCHAR NOT NULL
            );
        """)
        self.con.execute("""
            CREATE TABLE IF NOT EXISTS meta.dq_test_results (
                run_id VARCHAR NOT NULL, executed_at VARCHAR NOT NULL, layer VARCHAR NOT NULL,
                dq_dimension VARCHAR NOT NULL, test_name VARCHAR NOT NULL, table_name VARCHAR NOT NULL,
                status VARCHAR NOT NULL, failed_rows INTEGER NOT NULL, total_rows INTEGER NOT NULL,
                details VARCHAR
            );
        """)

    def table_exists(self, table: str) -> bool:
        return bool(self.con.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_schema='bronze' AND table_name=?",
            [table]).fetchall()[0][0])

    def replace_table(self, table: str, df: pd.DataFrame) -> None:
        self.con.register("tmp_df", df)
        self.con.execute(f"CREATE OR REPLACE TABLE bronze.{table} AS SELECT * FROM tmp_df;")
        self.con.unregister("tmp_df")

    def append_rows(self, table: str, df: pd.DataFrame) -> None:
        self.con.register("tmp_df", df)
        self.con.execute(f"INSERT INTO bronze.{table} BY NAME SELECT * FROM tmp_df;")
        self.con.unregister("tmp_df")

    def existing_ids(self, table: str, pk: str) -> set[str]:
        return {str(r[0]) for r in self.con.execute(f"SELECT DISTINCT {pk} FROM bronze.{table}").fetchall()}

    def dataset_mode(self, table: str) -> str | None:
        rows = self.con.execute(f"SELECT DISTINCT _dataset_mode FROM bronze.{table} LIMIT 1").fetchall()
        return rows[0][0] if rows else None

    def get_watermark(self, table: str) -> str | None:
        rows = self.con.execute(
            "SELECT last_watermark FROM meta.ingestion_state WHERE source_table=?", [table]).fetchall()
        return rows[0][0] if rows else None

    def save_state(self, table, watermark, batch_id, rows, at) -> None:
        self.con.execute("DELETE FROM meta.ingestion_state WHERE source_table=?", [table])
        self.con.execute(
            "INSERT INTO meta.ingestion_state VALUES (?, ?, ?, ?, 'success', ?)",
            [table, watermark, batch_id, rows, at])

    def reset_state(self) -> None:
        self.con.execute("DELETE FROM meta.ingestion_state;")
        for t in TABLES:
            self.con.execute(f"DROP TABLE IF EXISTS bronze.{t};")

    def close(self) -> None:
        self.con.close()


class PostgresWarehouse(Warehouse):
    """Bronze in Postgres stores every source column as TEXT (raw = untyped); Silver casts."""
    engine = "postgres"

    def __init__(self, dsn: str):
        import psycopg
        self.dsn = dsn
        self.conn = psycopg.connect(dsn, autocommit=False)

    def _exec(self, sql: str, params: Any = None):
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall() if cur.description else None

    def init_schemas(self) -> None:
        for s in ("bronze", "silver", "gold", "meta"):
            self._exec(f"CREATE SCHEMA IF NOT EXISTS {s};")
        self._exec("""
            CREATE TABLE IF NOT EXISTS meta.ingestion_state (
                source_table TEXT PRIMARY KEY,
                last_watermark TEXT,
                last_batch_id TEXT NOT NULL,
                rows_ingested INTEGER NOT NULL,
                status TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)
        self._exec("""
            CREATE TABLE IF NOT EXISTS meta.dq_test_results (
                run_id TEXT NOT NULL, executed_at TEXT NOT NULL, layer TEXT NOT NULL,
                dq_dimension TEXT NOT NULL, test_name TEXT NOT NULL, table_name TEXT NOT NULL,
                status TEXT NOT NULL, failed_rows INTEGER NOT NULL, total_rows INTEGER NOT NULL,
                details TEXT
            );
        """)
        self.conn.commit()

    def table_exists(self, table: str) -> bool:
        return self._exec("SELECT to_regclass(%s) IS NOT NULL", (f"bronze.{table}",))[0][0]

    @staticmethod
    def _as_text(df: pd.DataFrame) -> list[tuple]:
        return [tuple(None if pd.isna(v) else str(v) for v in row) for row in df.itertuples(index=False)]

    def _insert(self, table: str, df: pd.DataFrame) -> None:
        cols = ", ".join(f'"{c}"' for c in df.columns)
        ph = ", ".join(["%s"] * len(df.columns))
        with self.conn.cursor() as cur:
            cur.executemany(f'INSERT INTO bronze."{table}" ({cols}) VALUES ({ph})', self._as_text(df))

    def replace_table(self, table: str, df: pd.DataFrame) -> None:
        col_defs = ", ".join(f'"{c}" TEXT' for c in df.columns)
        self._exec(f'DROP TABLE IF EXISTS bronze."{table}";')
        self._exec(f'CREATE TABLE bronze."{table}" ({col_defs});')
        self._insert(table, df)
        self.conn.commit()

    def append_rows(self, table: str, df: pd.DataFrame) -> None:
        self._insert(table, df)
        self.conn.commit()

    def existing_ids(self, table: str, pk: str) -> set[str]:
        return {r[0] for r in self._exec(f'SELECT DISTINCT "{pk}" FROM bronze."{table}"')}

    def dataset_mode(self, table: str) -> str | None:
        rows = self._exec(f'SELECT _dataset_mode FROM bronze."{table}" LIMIT 1')
        return rows[0][0] if rows else None

    def get_watermark(self, table: str) -> str | None:
        rows = self._exec("SELECT last_watermark FROM meta.ingestion_state WHERE source_table=%s", (table,))
        return rows[0][0] if rows else None

    def save_state(self, table, watermark, batch_id, rows, at) -> None:
        self._exec("""
            INSERT INTO meta.ingestion_state
                (source_table, last_watermark, last_batch_id, rows_ingested, status, updated_at)
            VALUES (%s, %s, %s, %s, 'success', %s)
            ON CONFLICT (source_table) DO UPDATE SET
                last_watermark = EXCLUDED.last_watermark, last_batch_id = EXCLUDED.last_batch_id,
                rows_ingested = EXCLUDED.rows_ingested, status = EXCLUDED.status,
                updated_at = EXCLUDED.updated_at;
        """, (table, watermark, batch_id, rows, at))
        self.conn.commit()

    def reset_state(self) -> None:
        self._exec("DELETE FROM meta.ingestion_state;")
        for t in TABLES:
            self._exec(f'DROP TABLE IF EXISTS bronze."{t}" CASCADE;')
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()


# --------------------------------------------------------------------------------------
# Load logic (engine-agnostic)
# --------------------------------------------------------------------------------------
def _parse_ts(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series, utc=True, errors="coerce")


def load_table(wh: Warehouse, table: str, df: pd.DataFrame, *, mode: str, batch_id: str,
               ingested_at: str, source_as_of: datetime | None) -> dict[str, Any]:
    source_name = "finbot_telegram_gemini" if table == "raw_gemini_payloads" else "finbot_oltp_qa"

    def with_audit(frame: pd.DataFrame) -> pd.DataFrame:
        frame = frame.copy()
        frame["_ingested_at"] = ingested_at
        frame["_source"] = source_name
        frame["_batch_id"] = batch_id
        frame["_dataset_mode"] = mode
        return frame

    if table not in INCREMENTAL_TABLES:
        wh.replace_table(table, with_audit(df))
        wh.save_state(table, None, batch_id, len(df), ingested_at)
        return {"table": f"bronze.{table}", "strategy": "snapshot", "rows_ingested": len(df), "watermark": None}

    pk, wm_col = INCREMENTAL_TABLES[table]
    ts = _parse_ts(df[wm_col])
    if source_as_of is not None:
        # Simulate the source as it was at `source_as_of`: rows registered later don't exist yet.
        df, ts = df[ts <= source_as_of], ts[ts <= source_as_of]

    previous_wm = wh.get_watermark(table) if wh.table_exists(table) else None
    if previous_wm is None:
        new_rows = df                                   # first load: take everything
        strategy = "incremental (initial)"
    else:
        candidates = df[ts >= pd.Timestamp(previous_wm)]   # >= : re-read the boundary timestamp...
        known = wh.existing_ids(table, pk)
        new_rows = candidates[~candidates[pk].astype(str).isin(known)]  # ...but skip ids already loaded
        strategy = "incremental"

    if previous_wm is None:
        wh.replace_table(table, with_audit(new_rows))
    elif len(new_rows):
        wh.append_rows(table, with_audit(new_rows))

    new_ts = _parse_ts(new_rows[wm_col]).dropna()
    watermark = new_ts.max().isoformat() if len(new_ts) else previous_wm
    wh.save_state(table, watermark, batch_id, len(new_rows), ingested_at)
    return {"table": f"bronze.{table}", "strategy": strategy, "rows_ingested": len(new_rows),
            "watermark": watermark, "previous_watermark": previous_wm}


def ingest(wh: Warehouse, mode: str, *, strategy: str = "auto",
           source_as_of: datetime | None = None) -> dict[str, Any]:
    source_dir = SEED_OUTPUT_DIR / mode
    if not source_dir.exists():
        raise FileNotFoundError(f"Seed directory not found: {source_dir}. Run generate_synthetic_data.py first.")

    now = datetime.now(timezone.utc)
    batch_id = f"batch_{now.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    ingested_at = now.isoformat()

    wh.init_schemas()
    # Switching between the clean and defects datasets on the same warehouse would mix them
    # in the append-only tables, so a dataset switch forces a full refresh.
    previous_mode = wh.dataset_mode("transacoes") if wh.table_exists("transacoes") else None
    if strategy == "full" or (previous_mode and previous_mode != mode):
        wh.reset_state()
        strategy = "full"

    details = []
    for table in TABLES:
        csv_path = source_dir / f"{table}.csv"
        if not csv_path.exists():
            continue
        df = pd.read_csv(csv_path, dtype=str, keep_default_na=False).replace({"": None})
        details.append(load_table(wh, table, df, mode=mode, batch_id=batch_id,
                                  ingested_at=ingested_at, source_as_of=source_as_of))

    return {
        "engine": wh.engine, "mode": mode, "strategy": strategy, "batch_id": batch_id,
        "ingested_at": ingested_at,
        "source_as_of": source_as_of.isoformat() if source_as_of else None,
        "tables_loaded": len(details),
        "total_rows_ingested": sum(d["rows_ingested"] for d in details),
        "details": details,
    }


def parse_utc(value: str) -> datetime:
    """Accept '2026-09-30', '2026-09-30T23:59:59' (taken as UTC) or '...+00:00' (Airflow style)."""
    ts = pd.Timestamp(value)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    return ts.to_pydatetime()


def open_warehouse(engine: str, db_path: Path = DEFAULT_DUCKDB_PATH) -> Warehouse:
    if engine == "duckdb":
        return DuckDBWarehouse(db_path)
    return PostgresWarehouse(os.getenv("QA_WH_DSN", DEFAULT_PG_DSN))


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest FinBot synthetic datasets into the Bronze layer.")
    parser.add_argument("--mode", choices=["clean", "defects_injected"], default="defects_injected")
    parser.add_argument("--engine", choices=["duckdb", "postgres"], default="duckdb")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DUCKDB_PATH)
    parser.add_argument("--strategy", choices=["auto", "full"], default="auto",
                        help="auto = incremental for event tables, snapshot for the rest; full = reset and reload")
    parser.add_argument("--source-as-of", type=parse_utc,
                        help="Simulate the source at an earlier moment (ISO date/time; naive = UTC)")
    args = parser.parse_args()

    wh = open_warehouse(args.engine, args.db_path)
    try:
        summary = ingest(wh, args.mode, strategy=args.strategy, source_as_of=args.source_as_of)
    finally:
        wh.close()

    out_file = DATA_PLATFORM_DIR / "ingestion" / f"last_run_{args.mode}.json"
    out_file.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"[OK] Bronze ingestion complete ({summary['engine']} | mode={summary['mode']} | strategy={summary['strategy']})")
    print(f"     Batch ID: {summary['batch_id']} | Rows loaded this run: {summary['total_rows_ingested']}")
    for d in summary["details"]:
        if d["strategy"] != "snapshot":
            print(f"     {d['table']:<28} {d['strategy']:<22} +{d['rows_ingested']:<4} watermark -> {d['watermark']}")


if __name__ == "__main__":
    main()
