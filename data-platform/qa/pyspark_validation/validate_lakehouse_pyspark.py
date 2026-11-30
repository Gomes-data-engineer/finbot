"""
FinBot PySpark / Databricks Lakehouse Data Quality Validator
------------------------------------------------------------
Demonstrates enterprise PySpark & Delta Lake validation patterns aligned with
Databricks environments:
  1. Row Conservation Law across Bronze, Silver Clean, and Silver Quarantine
  2. Window-function duplicate detection (`F.row_number().over(Window.partitionBy(...))`)
  3. Record-level reconciliation (`DataFrame.exceptAll`) between Silver & Gold Marts
  4. Schema & null/domain-bound assertions on Gold Fact Parquet/Delta tables

Run in Databricks or any Linux/Spark environment with Java + PySpark installed:
    spark-submit data-platform/qa/pyspark_validation/validate_lakehouse_pyspark.py
"""

from __future__ import annotations

from pathlib import Path

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F


# Business rule shared with dbt (var `future_date_cutoff`): installments may be future-dated,
# but nothing beyond this date is plausible. Keep both values in sync.
FUTURE_DATE_CUTOFF = "2027-12-31"

LAKEHOUSE_DIR = Path(__file__).resolve().parents[2] / "lakehouse"


def build_spark(app_name: str = "FinBot-DQ-PySpark-Validator") -> SparkSession:
    return (
        SparkSession.builder
        .appName(app_name)
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )


def validate_row_conservation(
    bronze_tx: DataFrame,
    silver_clean: DataFrame,
    silver_quarantine: DataFrame,
) -> None:
    b_cnt = bronze_tx.count()
    s_cnt = silver_clean.count()
    q_cnt = silver_quarantine.count()
    assert b_cnt == s_cnt + q_cnt, (
        f"[FAIL] Row Conservation violated: bronze={b_cnt}, silver={s_cnt}, quarantine={q_cnt}"
    )
    print(f"[PASS] Row Conservation Law: {b_cnt} (Bronze) == {s_cnt} (Silver) + {q_cnt} (Quarantine)")


def validate_gold_uniqueness_and_bounds(fct_tx: DataFrame) -> None:
    w = Window.partitionBy("transaction_id").orderBy(F.col("competence_date"))
    dup_cnt = fct_tx.withColumn("rn", F.row_number().over(w)).filter(F.col("rn") > 1).count()
    null_cats = fct_tx.filter(F.col("category_id").isNull() | F.col("category_name").isNull()).count()
    future_cnt = fct_tx.filter(F.col("competence_date") > F.lit(FUTURE_DATE_CUTOFF)).count()

    assert dup_cnt == 0, f"[FAIL] Found {dup_cnt} duplicate transaction_ids in Gold"
    assert null_cats == 0, f"[FAIL] Found {null_cats} null categories in Gold"
    assert future_cnt == 0, f"[FAIL] Found {future_cnt} rows dated after {FUTURE_DATE_CUTOFF} in Gold"
    print(f"[PASS] Gold Fact Integrity: 0 duplicates, 0 null categories, 0 future dates ({fct_tx.count()} rows)")


def reconcile_silver_vs_gold_mart(silver_clean: DataFrame, gold_mart: DataFrame) -> None:
    expected = (
        silver_clean
        .withColumn("competence_month", F.trunc("competence_date", "month"))
        .groupBy("user_id", "competence_month")
        .agg(
            F.count("*").alias("transaction_count"),
            F.round(F.sum("amount_brl"), 2).alias("net_cashflow_brl"),
        )
    )
    actual = gold_mart.select(
        "user_id",
        F.to_date("competence_month").alias("competence_month"),
        F.col("transaction_count").cast("long"),
        F.round(F.col("net_cashflow_brl"), 2).alias("net_cashflow_brl"),
    )

    diff_left = expected.exceptAll(actual).count()
    diff_right = actual.exceptAll(expected).count()
    assert diff_left == 0 and diff_right == 0, (
        f"[FAIL] Silver vs. Gold Mart mismatch: left_only={diff_left}, right_only={diff_right}"
    )
    print(f"[PASS] PySpark exceptAll Reconciliation: 0 diffs across {actual.count()} user-months")


def main() -> None:
    spark = build_spark()
    try:
        bronze_tx = spark.read.parquet(str(LAKEHOUSE_DIR / "bronze" / "transacoes.parquet"))
        silver_clean = spark.read.parquet(str(LAKEHOUSE_DIR / "silver" / "stg_transactions.parquet"))
        silver_quarantine = spark.read.parquet(str(LAKEHOUSE_DIR / "silver" / "quarantine_transactions.parquet"))
        gold_fct = spark.read.parquet(str(LAKEHOUSE_DIR / "gold" / "fct_transactions.parquet"))
        gold_mart = spark.read.parquet(str(LAKEHOUSE_DIR / "gold" / "mart_monthly_cashflow.parquet"))

        validate_row_conservation(bronze_tx, silver_clean, silver_quarantine)
        validate_gold_uniqueness_and_bounds(gold_fct)
        reconcile_silver_vs_gold_mart(silver_clean, gold_mart)
        print("[SUCCESS] All PySpark Lakehouse DQ checks passed.")
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
