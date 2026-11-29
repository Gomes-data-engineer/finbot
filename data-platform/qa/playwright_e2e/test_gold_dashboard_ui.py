"""
Playwright E2E UI-to-Gold Validation Test
-----------------------------------------
Mirrors enterprise BI / Power BI automated QA:
1. Launches headless browser via Playwright (uses system Edge/Chrome on Windows or Chromium in CI).
2. Opens the rendered Gold Analytics Dashboard (`gold_dashboard.html`).
3. Scrapes every rendered KPI element from the DOM.
4. Reconciles UI KPI values directly against live SQL queries on `gold.mart_monthly_cashflow`
   and `gold.mart_dq_scorecard` (0.00 BRL variance required).
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pytest
from playwright.sync_api import sync_playwright

from build_gold_dashboard import build_dashboard

DATA_PLATFORM_DIR = Path(__file__).resolve().parents[2]
DB_PATH = DATA_PLATFORM_DIR / "warehouse_qa.duckdb"


def _launch_browser(p):
    for channel in ("msedge", "chrome", None):
        try:
            if channel:
                return p.chromium.launch(headless=True, channel=channel)
            return p.chromium.launch(headless=True)
        except Exception:
            continue
    raise RuntimeError("No Chromium/Edge/Chrome browser available for Playwright.")


def test_ui_kpis_match_gold_warehouse():
    dashboard_path = build_dashboard()
    con = duckdb.connect(str(DB_PATH), read_only=True)
    expected_tx, expected_inc, expected_exp, expected_net = con.execute("""
        SELECT
            SUM(transaction_count),
            ROUND(SUM(CAST(total_income_brl AS DOUBLE)), 2),
            ROUND(SUM(CAST(total_expense_brl AS DOUBLE)), 2),
            ROUND(SUM(CAST(net_cashflow_brl AS DOUBLE)), 2)
        FROM gold.mart_monthly_cashflow;
    """).fetchone()
    expected_dims = con.execute("SELECT COUNT(DISTINCT dq_dimension) FROM gold.mart_dq_scorecard;").fetchone()[0]
    con.close()

    with sync_playwright() as p:
        browser = _launch_browser(p)
        page = browser.new_page()
        page.goto(dashboard_path.as_uri())

        ui_inc = float(page.locator("#kpi-income").get_attribute("data-value"))
        ui_exp = float(page.locator("#kpi-expense").get_attribute("data-value"))
        ui_net = float(page.locator("#kpi-net").get_attribute("data-value"))
        ui_tx = int(page.locator("#kpi-tx-count").get_attribute("data-value"))
        ui_dims = int(page.locator("#kpi-dq-dims").get_attribute("data-value"))

        browser.close()

    assert abs(ui_inc - expected_inc) < 0.01, f"Income mismatch: UI={ui_inc} vs Gold={expected_inc}"
    assert abs(ui_exp - expected_exp) < 0.01, f"Expense mismatch: UI={ui_exp} vs Gold={expected_exp}"
    assert abs(ui_net - expected_net) < 0.01, f"Net Cashflow mismatch: UI={ui_net} vs Gold={expected_net}"
    assert ui_tx == int(expected_tx), f"Tx count mismatch: UI={ui_tx} vs Gold={expected_tx}"
    assert ui_dims == int(expected_dims), f"DQ dims mismatch: UI={ui_dims} vs Gold={expected_dims}"
