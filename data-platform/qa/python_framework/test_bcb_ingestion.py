"""Unit tests for the Banco Central loader (no network: requests is mocked)."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path
from unittest import mock

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ingestion"))
import ingest_bcb  # noqa: E402

GOOD = [{"data": "01/09/2026", "valor": "0.82"}, {"data": "01/10/2026", "valor": "0.14"}]


@pytest.mark.parametrize("payload", [
    [],                                              # empty
    {"erro": "serie nao encontrada"},                # error object instead of a list
    [{"data": "2026-10-01", "valor": "0.14"}],       # wrong date format
    [{"data": "01/10/2026", "valor": "n/a"}],        # non-numeric value
    [{"data": "01/10/2026"}],                        # missing field
])
def test_malformed_payload_is_rejected(payload):
    with pytest.raises(ValueError):
        ingest_bcb.validate_payload(payload)


def test_fixture_is_valid_public_data():
    import json
    rows = ingest_bcb.validate_payload(json.loads(ingest_bcb.FIXTURE.read_text(encoding="utf-8")))
    assert len(rows) >= 12


def _response(json_body):
    r = mock.Mock()
    r.raise_for_status.return_value = None
    r.json.return_value = json_body
    return r


def test_retries_then_succeeds():
    calls = [requests.ConnectionError("reset"), requests.Timeout("slow"), _response(GOOD)]
    with mock.patch.object(ingest_bcb.requests, "get", side_effect=calls) as get, \
         mock.patch.object(ingest_bcb.time, "sleep") as sleep:
        rows = ingest_bcb.fetch_series(date(2026, 1, 1), date(2026, 11, 29))
    assert rows == GOOD
    assert get.call_count == 3
    assert [c.args[0] for c in sleep.call_args_list] == [2.0, 4.0]    # exponential backoff


def test_gives_up_after_max_retries():
    with mock.patch.object(ingest_bcb.requests, "get", side_effect=requests.ConnectionError("down")), \
         mock.patch.object(ingest_bcb.time, "sleep"):
        with pytest.raises(RuntimeError, match="after 4 attempts"):
            ingest_bcb.fetch_series(date(2026, 1, 1), date(2026, 11, 29))
