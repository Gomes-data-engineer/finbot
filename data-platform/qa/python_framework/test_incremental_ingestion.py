"""
Tests for watermark-based incremental ingestion (data-platform/ingestion/ingest_to_bronze.py).

The three properties every incremental loader must have:
  1. Equivalence  - "yesterday's load + today's load" == "one full load of today".
  2. Idempotency  - running the same load twice adds nothing the second time.
  3. Late arrivals - a row with the SAME timestamp as the current watermark, which shows up
                     after the previous run, is still loaded (the classic `>` vs `>=` bug).
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

DATA_PLATFORM_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(DATA_PLATFORM_DIR / "ingestion"))

import ingest_to_bronze as ing  # noqa: E402

MODE = "defects_injected"
SPLIT = datetime(2026, 9, 30, 23, 59, 59, tzinfo=timezone.utc)


def _bronze(wh: ing.DuckDBWarehouse, table: str) -> pd.DataFrame:
    df = wh.con.execute(f"SELECT * FROM bronze.{table}").df()
    df = df.drop(columns=ing.AUDIT_COLUMNS)
    return df.sort_values(list(df.columns)).reset_index(drop=True)


@pytest.fixture(scope="module", autouse=True)
def _require_seed():
    if not (ing.SEED_OUTPUT_DIR / MODE).exists():
        pytest.skip("Run seed/generate_synthetic_data.py --inject-defects first")


def test_two_incremental_loads_equal_one_full_load(tmp_path):
    full = ing.DuckDBWarehouse(tmp_path / "full.duckdb")
    ing.ingest(full, MODE, strategy="full")

    inc = ing.DuckDBWarehouse(tmp_path / "inc.duckdb")
    day1 = ing.ingest(inc, MODE, source_as_of=SPLIT)
    day2 = ing.ingest(inc, MODE)

    for table in ing.INCREMENTAL_TABLES:
        d1 = next(d for d in day1["details"] if d["table"] == f"bronze.{table}")["rows_ingested"]
        d2 = next(d for d in day2["details"] if d["table"] == f"bronze.{table}")["rows_ingested"]
        assert d1 > 0 and d2 > 0, f"{table}: the split should leave rows for both days"
        pd.testing.assert_frame_equal(_bronze(full, table), _bronze(inc, table))
    full.close(); inc.close()


def test_rerun_is_idempotent(tmp_path):
    wh = ing.DuckDBWarehouse(tmp_path / "wh.duckdb")
    ing.ingest(wh, MODE)
    before = {t: len(_bronze(wh, t)) for t in ing.INCREMENTAL_TABLES}

    rerun = ing.ingest(wh, MODE)

    for t in ing.INCREMENTAL_TABLES:
        loaded = next(d for d in rerun["details"] if d["table"] == f"bronze.{t}")["rows_ingested"]
        assert loaded == 0
        assert len(_bronze(wh, t)) == before[t]
    wh.close()


def test_late_row_with_same_timestamp_as_watermark_is_not_lost(tmp_path):
    wh = ing.DuckDBWarehouse(tmp_path / "wh.duckdb")
    wh.init_schemas()
    ts = "2026-11-01T10:00:00+00:00"
    first = pd.DataFrame({"id": ["a"], "data_registro": [ts], "valor": ["10.00"]})
    late = pd.DataFrame({"id": ["a", "b"], "data_registro": [ts, ts], "valor": ["10.00", "20.00"]})
    kw = dict(mode=MODE, ingested_at=ts, source_as_of=None)

    ing.load_table(wh, "transacoes", first, batch_id="b1", **kw)
    result = ing.load_table(wh, "transacoes", late, batch_id="b2", **kw)

    assert result["rows_ingested"] == 1                       # only "b"; "a" was skipped as known
    assert sorted(_bronze(wh, "transacoes")["id"]) == ["a", "b"]
    wh.close()
