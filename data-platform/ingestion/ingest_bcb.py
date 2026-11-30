"""
Banco Central do Brasil (SGS) -> Bronze: monthly IPCA inflation
----------------------------------------------------------------
A second, external source for the warehouse. SGS series 433 is the official monthly IPCA
(% change in consumer prices). Gold uses it to express past spending in today's money.

Pattern: SNAPSHOT. The series is tiny (one row per month) and the Banco Central may revise
past values, so every run replaces bronze.bcb_ipca_monthly with the full current series.

Network calls retry with exponential backoff. `--offline` reads a committed snapshot of the
same public data (seed/fixtures/bcb_sgs_433_ipca.json) so CI never depends on an external API.
"""

from __future__ import annotations

import argparse
import json
import time
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
import requests

from ingest_to_bronze import DEFAULT_DUCKDB_PATH, open_warehouse

SERIES_ID = 433  # IPCA, monthly % change
API_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{series}/dados"
FIXTURE = Path(__file__).resolve().parent.parent / "seed" / "fixtures" / "bcb_sgs_433_ipca.json"
TABLE = "bcb_ipca_monthly"


def fetch_series(start: date, end: date, *, retries: int = 4, backoff_s: float = 2.0) -> list[dict]:
    params = {"formato": "json", "dataInicial": start.strftime("%d/%m/%Y"), "dataFinal": end.strftime("%d/%m/%Y")}
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(API_URL.format(series=SERIES_ID), params=params, timeout=30,
                                headers={"User-Agent": "finbot-data-pipeline"})
            resp.raise_for_status()
            return validate_payload(resp.json())
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            if attempt < retries:
                wait = backoff_s * 2 ** (attempt - 1)   # 2s, 4s, 8s ...
                print(f"[WARN] BCB attempt {attempt}/{retries} failed ({exc}); retrying in {wait:.0f}s")
                time.sleep(wait)
    raise RuntimeError(f"Banco Central API failed after {retries} attempts: {last_error}")


def validate_payload(payload: object) -> list[dict]:
    """Fail loudly on a malformed response instead of loading garbage into Bronze."""
    if not isinstance(payload, list) or not payload:
        raise ValueError("expected a non-empty JSON list")
    for row in payload:
        if not isinstance(row, dict) or set(row) != {"data", "valor"}:
            raise ValueError(f"unexpected row shape: {row!r}")
        datetime.strptime(row["data"], "%d/%m/%Y")
        float(row["valor"])
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Load monthly IPCA (BCB SGS 433) into Bronze.")
    parser.add_argument("--engine", choices=["duckdb", "postgres"], default="duckdb")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DUCKDB_PATH)
    parser.add_argument("--start", type=date.fromisoformat, default=date(2025, 1, 1))
    parser.add_argument("--offline", action="store_true", help="Use the committed fixture instead of the API")
    args = parser.parse_args()

    if args.offline:
        rows = validate_payload(json.loads(FIXTURE.read_text(encoding="utf-8")))
        source = "bcb_sgs_fixture"
    else:
        rows = fetch_series(args.start, date.today())
        source = "bcb_sgs_api"

    now = datetime.now(timezone.utc)
    batch_id = f"bcb_{now.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    df = pd.DataFrame(rows).astype(str)
    df["series_id"] = str(SERIES_ID)
    df["_ingested_at"] = now.isoformat()
    df["_source"] = source
    df["_batch_id"] = batch_id

    wh = open_warehouse(args.engine, args.db_path)
    try:
        wh.init_schemas()
        wh.replace_table(TABLE, df)
        wh.save_state(TABLE, rows[-1]["data"], batch_id, len(df), now.isoformat())
    finally:
        wh.close()
    print(f"[OK] bronze.{TABLE}: {len(df)} months from {source} ({rows[0]['data']} .. {rows[-1]['data']})")


if __name__ == "__main__":
    main()
