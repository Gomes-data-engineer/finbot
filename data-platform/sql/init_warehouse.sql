-- FinBot QA Data Warehouse Initialization
-- Separates Analytics (OLAP) from the Transactional App (OLTP)

CREATE SCHEMA IF NOT EXISTS bronze;
CREATE SCHEMA IF NOT EXISTS silver;
CREATE SCHEMA IF NOT EXISTS gold;
CREATE SCHEMA IF NOT EXISTS meta;

-- Watermark & batch tracking for idempotent ingestion
CREATE TABLE IF NOT EXISTS meta.ingestion_state (
    source_table TEXT PRIMARY KEY,
    last_watermark TIMESTAMP WITH TIME ZONE,
    last_batch_id TEXT NOT NULL,
    rows_ingested INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK (status IN ('success', 'failed', 'partial')),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL
);

-- Audit log of every Data Quality test execution (feeds gold.mart_dq_scorecard)
CREATE TABLE IF NOT EXISTS meta.dq_test_results (
    run_id TEXT NOT NULL,
    executed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    layer TEXT NOT NULL CHECK (layer IN ('oltp', 'bronze', 'silver', 'gold', 'ui')),
    dq_dimension TEXT NOT NULL CHECK (dq_dimension IN (
        'completeness', 'accuracy', 'consistency', 'uniqueness', 'validity', 'timeliness'
    )),
    test_name TEXT NOT NULL,
    table_name TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('PASS', 'FAIL', 'WARN')),
    failed_rows INTEGER NOT NULL DEFAULT 0,
    total_rows INTEGER NOT NULL DEFAULT 0,
    details TEXT
);

-- Raw semi-structured Gemini AI payloads (Bronze landing table for contract & drift testing)
CREATE TABLE IF NOT EXISTS bronze.raw_gemini_payloads (
    payload_id TEXT NOT NULL,
    id_usuario TEXT,
    raw_json JSONB NOT NULL,
    schema_version TEXT NOT NULL,
    _ingested_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    _source TEXT NOT NULL DEFAULT 'finbot_telegram_gemini',
    _batch_id TEXT NOT NULL
);
