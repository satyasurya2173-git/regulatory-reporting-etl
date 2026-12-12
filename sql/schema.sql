-- Canonical warehouse schema (SQLite). Every table is keyed by customer so many
-- customers can share one database without their data mixing.
CREATE TABLE IF NOT EXISTS funds (
    customer TEXT NOT NULL, fund_id TEXT NOT NULL, fund_name TEXT, lei TEXT NOT NULL,
    base_currency TEXT NOT NULL, nav REAL,
    PRIMARY KEY (customer, fund_id)
);
CREATE TABLE IF NOT EXISTS instruments (
    customer TEXT NOT NULL, isin TEXT NOT NULL, instrument_name TEXT,
    asset_class TEXT NOT NULL, currency TEXT,
    PRIMARY KEY (customer, isin)
);
CREATE TABLE IF NOT EXISTS positions (
    customer TEXT NOT NULL, fund_id TEXT NOT NULL, isin TEXT NOT NULL, as_of_date TEXT NOT NULL,
    quantity REAL, market_value REAL NOT NULL, notional_value REAL, currency TEXT,
    PRIMARY KEY (customer, fund_id, isin, as_of_date)
);
CREATE TABLE IF NOT EXISTS transactions (
    customer TEXT NOT NULL, txn_id TEXT NOT NULL, fund_id TEXT NOT NULL, isin TEXT NOT NULL,
    trade_date TEXT NOT NULL, side TEXT NOT NULL, quantity REAL NOT NULL, price REAL NOT NULL,
    currency TEXT, venue_mic TEXT, counterparty_lei TEXT,
    PRIMARY KEY (customer, txn_id)
);
CREATE TABLE IF NOT EXISTS dq_quarantine (
    run_id TEXT NOT NULL, customer TEXT NOT NULL, entity TEXT NOT NULL, row_ref TEXT NOT NULL,
    rule_id TEXT NOT NULL, reason TEXT NOT NULL, record_json TEXT
);
CREATE TABLE IF NOT EXISTS audit_log (
    run_id TEXT NOT NULL, ts_utc TEXT NOT NULL, customer TEXT, step TEXT NOT NULL, detail TEXT
);
CREATE TABLE IF NOT EXISTS recon_results (
    run_id TEXT NOT NULL, customer TEXT NOT NULL, check_id TEXT NOT NULL, description TEXT,
    expected REAL, actual REAL, passed INTEGER NOT NULL
);
