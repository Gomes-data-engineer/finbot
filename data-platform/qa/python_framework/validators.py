"""
FinBot Reusable Python Data Quality Validation Framework
--------------------------------------------------------
Provides reusable Pandas & YAML Data Contract validators for:
1. Semi-structured JSON schema drift detection (Gemini payloads / partner files)
2. Legacy SQL Report vs. New Gold Mart reconciliation (regression testing)
3. Bronze-to-Silver Row Conservation verification
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
import yaml


def validate_gemini_contract(
    con: duckdb.DuckDBPyConnection,
    contract_path: Path,
) -> dict[str, Any]:
    """Validates bronze.raw_gemini_payloads against DATA_CONTRACT_GEMINI.yaml."""
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    required_specs = contract["schema"]["required_keys"]

    df = con.execute("SELECT payload_id, schema_version, raw_json FROM bronze.raw_gemini_payloads;").fetchdf()
    violations: list[dict[str, Any]] = []

    for row in df.itertuples(index=False):
        try:
            payload = json.loads(row.raw_json)
        except json.JSONDecodeError:
            violations.append({"payload_id": row.payload_id, "reason": "invalid_json"})
            continue

        row_errors = []
        for spec in required_specs:
            key = spec["name"]
            if key not in payload or payload[key] is None:
                row_errors.append(f"missing_key:{key}")
                continue
            val = payload[key]
            expected_type = spec["type"]
            if expected_type == "number" and not isinstance(val, (int, float)):
                row_errors.append(f"wrong_type:{key}={type(val).__name__}")
            elif expected_type == "integer" and not isinstance(val, int):
                row_errors.append(f"wrong_type:{key}={type(val).__name__}")
            elif expected_type == "string" and not isinstance(val, str):
                row_errors.append(f"wrong_type:{key}={type(val).__name__}")
            if "allowed_values" in spec and val not in spec["allowed_values"]:
                row_errors.append(f"invalid_enum:{key}={val}")

        if row_errors:
            violations.append({
                "payload_id": row.payload_id,
                "schema_version": row.schema_version,
                "errors": row_errors,
            })

    return {
        "total_payloads": len(df),
        "valid_payloads": len(df) - len(violations),
        "drifted_payloads": len(violations),
        "violations": violations,
    }


def reconcile_legacy_vs_gold_cashflow(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """
    Regression Test: Compares a 'Legacy SQL' monthly cashflow query (directly over
    Silver deduplicated data) against the new Gold Mart (`gold.mart_monthly_cashflow`)
    using Pandas DataFrame reconciliation.
    """
    legacy_df = con.execute("""
        SELECT
            user_id,
            CAST(DATE_TRUNC('month', competence_date) AS DATE) AS competence_month,
            COUNT(*) AS legacy_tx_count,
            ROUND(SUM(CASE WHEN amount_brl >= 0 THEN amount_brl ELSE 0 END), 2) AS legacy_income,
            ROUND(SUM(CASE WHEN amount_brl < 0 THEN ABS(amount_brl) ELSE 0 END), 2) AS legacy_expense,
            ROUND(SUM(amount_brl), 2) AS legacy_net
        FROM silver.stg_transactions
        GROUP BY 1, 2
    """).fetchdf()

    gold_df = con.execute("""
        SELECT
            user_id,
            competence_month,
            transaction_count AS gold_tx_count,
            ROUND(CAST(total_income_brl AS DOUBLE), 2) AS gold_income,
            ROUND(CAST(total_expense_brl AS DOUBLE), 2) AS gold_expense,
            ROUND(CAST(net_cashflow_brl AS DOUBLE), 2) AS gold_net
        FROM gold.mart_monthly_cashflow
    """).fetchdf()

    merged = pd.merge(
        legacy_df,
        gold_df,
        on=["user_id", "competence_month"],
        how="outer",
        indicator=True,
    )

    unmatched_keys = merged[merged["_merge"] != "both"]
    matched = merged[merged["_merge"] == "both"].copy()
    matched["net_diff"] = (matched["legacy_net"] - matched["gold_net"]).abs()
    matched["count_diff"] = (matched["legacy_tx_count"] - matched["gold_tx_count"]).abs()
    value_mismatches = matched[(matched["net_diff"] > 0.01) | (matched["count_diff"] > 0)]

    return {
        "legacy_rows": len(legacy_df),
        "gold_rows": len(gold_df),
        "unmatched_keys": len(unmatched_keys),
        "value_mismatches": len(value_mismatches),
        "max_net_diff_brl": float(matched["net_diff"].max()) if not matched.empty else 0.0,
        "status": "PASS" if (len(unmatched_keys) == 0 and len(value_mismatches) == 0) else "FAIL",
    }
