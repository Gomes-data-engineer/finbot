"""
Build FinBot Gold Analytics BI Dashboard (HTML) from Warehouse Gold Layer
-------------------------------------------------------------------------
Renders a clean BI dashboard directly from `gold.mart_monthly_cashflow` and
`gold.mart_dq_scorecard` so our Playwright E2E test can validate UI-to-Gold
KPI accuracy (mirroring automated Power BI / web dashboard QA validation).
"""

from __future__ import annotations

from pathlib import Path
import duckdb

DATA_PLATFORM_DIR = Path(__file__).resolve().parents[2]
DB_PATH = DATA_PLATFORM_DIR / "warehouse_qa.duckdb"
OUT_HTML = Path(__file__).resolve().parent / "gold_dashboard.html"


def build_dashboard() -> Path:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    row = con.execute("""
        SELECT
            SUM(transaction_count) AS tx_count,
            ROUND(SUM(CAST(total_income_brl AS DOUBLE)), 2) AS total_income,
            ROUND(SUM(CAST(total_expense_brl AS DOUBLE)), 2) AS total_expense,
            ROUND(SUM(CAST(net_cashflow_brl AS DOUBLE)), 2) AS net_cashflow
        FROM gold.mart_monthly_cashflow;
    """).fetchone()
    dq_dims = con.execute("SELECT COUNT(DISTINCT dq_dimension) FROM gold.mart_dq_scorecard;").fetchone()[0]
    quarantined = con.execute("SELECT COUNT(*) FROM silver.quarantine_transactions;").fetchone()[0]
    con.close()

    tx_count, total_income, total_expense, net_cashflow = row

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>FinBot Gold Analytics BI Dashboard</title>
  <style>
    body {{ font-family: 'Segoe UI', system-ui, sans-serif; background: #0b1120; color: #f8fafc; padding: 2rem; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; margin-top: 1.5rem; }}
    .card {{ background: #111827; border: 1px solid #334155; border-radius: 12px; padding: 1.25rem; }}
    .val {{ font-size: 1.8rem; font-weight: 800; color: #38bdf8; }}
    .lbl {{ color: #94a3b8; font-size: 0.8rem; text-transform: uppercase; margin-top: 0.3rem; }}
  </style>
</head>
<body>
  <h1>FinBot Gold Layer &mdash; Executive Cashflow &amp; DQ Dashboard</h1>
  <p style="color:#94a3b8;">Source: <code>gold.mart_monthly_cashflow</code> &amp; <code>gold.mart_dq_scorecard</code></p>
  <div class="grid">
    <div class="card"><div class="val" id="kpi-income" data-value="{total_income:.2f}">R$ {total_income:,.2f}</div><div class="lbl">Total Income (BRL)</div></div>
    <div class="card"><div class="val" id="kpi-expense" data-value="{total_expense:.2f}">R$ {total_expense:,.2f}</div><div class="lbl">Total Expense (BRL)</div></div>
    <div class="card"><div class="val" id="kpi-net" data-value="{net_cashflow:.2f}">R$ {net_cashflow:,.2f}</div><div class="lbl">Net Cashflow (BRL)</div></div>
    <div class="card"><div class="val" id="kpi-tx-count" data-value="{int(tx_count)}">{int(tx_count)}</div><div class="lbl">Clean Gold Transactions</div></div>
    <div class="card"><div class="val" id="kpi-quarantine" data-value="{int(quarantined)}">{int(quarantined)}</div><div class="lbl">Quarantined Rows</div></div>
    <div class="card"><div class="val" id="kpi-dq-dims" data-value="{int(dq_dims)}">{int(dq_dims)}</div><div class="lbl">DQ Dimensions Monitored</div></div>
  </div>
</body>
</html>
"""
    OUT_HTML.write_text(html, encoding="utf-8")
    return OUT_HTML


if __name__ == "__main__":
    p = build_dashboard()
    print(f"[OK] Rendered Gold BI Dashboard at {p}")
