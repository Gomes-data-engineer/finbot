"""
Failure alerts for the FinBot DAG, sent through the same Telegram bot the app already uses.

Configuration (environment variables, never hard-coded):
    FINBOT_ALERT_TELEGRAM_TOKEN    bot token
    FINBOT_ALERT_TELEGRAM_CHAT_ID  chat that receives alerts
If either is missing the alert is only logged, so local runs and CI never need secrets.
"""

from __future__ import annotations

import logging
import os

import requests

log = logging.getLogger(__name__)
TELEGRAM_URL = "https://api.telegram.org/bot{token}/sendMessage"


def build_failure_message(context: dict) -> str:
    ti = context["task_instance"]
    exc = context.get("exception")
    return (
        "🔴 FinBot pipeline failed\n"
        f"DAG: {ti.dag_id}\n"
        f"Task: {ti.task_id} (try {ti.try_number})\n"
        f"Run: {context.get('run_id')}\n"
        f"Error: {str(exc)[:300] if exc else 'n/a'}\n"
        f"Log: {getattr(ti, 'log_url', 'see Airflow UI')}"
    )


def notify_telegram_on_failure(context: dict) -> None:
    """Airflow on_failure_callback. Must never raise: a broken alert must not hide the real error."""
    message = build_failure_message(context)
    token = os.getenv("FINBOT_ALERT_TELEGRAM_TOKEN")
    chat_id = os.getenv("FINBOT_ALERT_TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        log.warning("Telegram alert not configured; failure message was:\n%s", message)
        return
    try:
        resp = requests.post(TELEGRAM_URL.format(token=token),
                             json={"chat_id": chat_id, "text": message}, timeout=10)
        resp.raise_for_status()
    except requests.RequestException as exc:
        log.error("Could not send Telegram alert (%s). Message was:\n%s", exc, message)
