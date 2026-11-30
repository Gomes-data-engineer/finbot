"""
DAG tests: run with Airflow installed (CI job "airflow-dag").

DAG integrity tests are the cheapest Airflow safety net: a syntax error or a broken
import in a DAG file makes the DAG silently disappear from the scheduler.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

DAGS_DIR = Path(__file__).resolve().parents[1] / "dags"
sys.path.insert(0, str(DAGS_DIR))

try:  # Airflow 3.1+ location
    from airflow.dag_processing.dagbag import DagBag  # noqa: E402
except ImportError:  # pragma: no cover
    from airflow.models import DagBag  # noqa: E402

import finbot_alerts  # noqa: E402


@pytest.fixture(scope="module")
def dag():
    bag = DagBag(dag_folder=str(DAGS_DIR))  # examples are off via AIRFLOW__CORE__LOAD_EXAMPLES
    assert bag.import_errors == {}, f"DAG import errors: {bag.import_errors}"
    return bag.get_dag("finbot_daily")


def test_dag_loads(dag):
    assert dag is not None
    assert dag.catchup is False
    assert dag.max_active_runs == 1


def test_task_graph(dag):
    deps = {t.task_id: sorted(t.downstream_task_ids) for t in dag.tasks}
    assert deps == {
        "extract_app_to_bronze": ["reconcile_bronze"],
        "extract_bcb_ipca": ["reconcile_bronze"],
        "reconcile_bronze": ["dbt_source_freshness"],
        "dbt_source_freshness": ["dbt_build"],
        "dbt_build": [],
    }


def test_every_task_alerts_on_failure_and_has_a_timeout(dag):
    for task in dag.tasks:
        callbacks = task.on_failure_callback
        callbacks = callbacks if isinstance(callbacks, (list, tuple)) else [callbacks]
        names = [getattr(cb, "__name__", "") for cb in callbacks]
        assert "notify_telegram_on_failure" in names, task.task_id
        assert task.execution_timeout is not None, task.task_id


def test_retry_policy(dag):
    assert dag.get_task("extract_bcb_ipca").retries == 4   # flaky external API
    assert dag.get_task("dbt_build").retries == 0          # failing data tests won't fix themselves


def _context():
    ti = SimpleNamespace(dag_id="finbot_daily", task_id="dbt_build", try_number=1,
                         log_url="http://localhost:8080/log")
    return {"task_instance": ti, "run_id": "manual__2026-11-29", "exception": RuntimeError("3 tests failed")}


def test_alert_message_names_the_failure():
    msg = finbot_alerts.build_failure_message(_context())
    assert "dbt_build" in msg and "3 tests failed" in msg and "finbot_daily" in msg


def test_alert_without_config_only_logs(monkeypatch):
    monkeypatch.delenv("FINBOT_ALERT_TELEGRAM_TOKEN", raising=False)
    with mock.patch.object(finbot_alerts.requests, "post") as post:
        finbot_alerts.notify_telegram_on_failure(_context())
    post.assert_not_called()


def test_alert_with_config_posts_to_telegram(monkeypatch):
    monkeypatch.setenv("FINBOT_ALERT_TELEGRAM_TOKEN", "test-token")
    monkeypatch.setenv("FINBOT_ALERT_TELEGRAM_CHAT_ID", "123")
    with mock.patch.object(finbot_alerts.requests, "post") as post:
        finbot_alerts.notify_telegram_on_failure(_context())
    url = post.call_args.args[0]
    assert url == "https://api.telegram.org/bottest-token/sendMessage"
    assert post.call_args.kwargs["json"]["chat_id"] == "123"


def test_alert_never_raises_when_telegram_is_down(monkeypatch):
    monkeypatch.setenv("FINBOT_ALERT_TELEGRAM_TOKEN", "t")
    monkeypatch.setenv("FINBOT_ALERT_TELEGRAM_CHAT_ID", "1")
    with mock.patch.object(finbot_alerts.requests, "post",
                           side_effect=finbot_alerts.requests.ConnectionError("down")):
        finbot_alerts.notify_telegram_on_failure(_context())   # must not raise
