# Regulatory Reporting ETL Pipeline

A config-driven ETL pipeline that takes fund data from customers who each send it in a
different format, cleans and validates it, loads it into a SQLite warehouse, reconciles every
row, and produces **AIFMD-style fund summaries** and **MiFID II-style transaction extracts**.

> **Data note:** all data is synthetic (`scripts/generate_sample_data.py`), with deliberate errors
> planted so every quality rule is exercised. The regulatory outputs are simplified,
> *inspired by* AIFMD Annex IV and MiFID II RTS 22; they are not complete regulatory filings.

## What it does

```
customer feeds          YAML mapping        15 quality rules       SQLite warehouse
 CSV  (alpha_capital) ─┐                     ┌─> clean rows ──────> funds, instruments,
                       ├─> canonical model ──┤                      positions, transactions
 JSON (beacon_funds) ──┘                     └─> quarantine (with reasons)
                                                        │
                       reconciliation (10 checks per customer) <─┘
                                    │
          reports: AIFMD fund summary, exposure by asset class, MiFID transactions
                                    │
                manifest.json: SHA-256 of every input and output + audit log
```

## Results on the sample data

| Customer | Format | Rows in | Loaded | Quarantined | Reconciliation |
|---|---|---|---|---|---|
| alpha_capital | 4 CSV files | 323 | 284 | 39 | 10/10 passed |
| beacon_funds | 1 nested JSON | 276 | 265 | 11 | 10/10 passed |

- All **15 data-quality rules** catch their planted errors (see `docs/sample_output/*/dq_exceptions.csv`).
- **20/20 reconciliation checks** pass, and **24 pytest tests** pass.
- Example fund: Alpha Income Fund, NAV €28.9m, gross exposure €55.6m, **gross leverage 1.92×**.

## Onboarding a new customer = one YAML file

```yaml
positions:
  record_path: [funds, holdings]     # where the records sit inside the JSON
  meta: [[funds, id]]                # bring the parent fund id down onto each holding
  fields:
    fund_id: funds.id
    market_value: {source: marketValue.amount, transform: [number]}
    as_of_date: {source: asOf, transform: [date]}
```

## The 15 data-quality rules

| ID | Entity | Rule |
|---|---|---|
| DQ01 | funds | fund_id is present |
| DQ02 | funds | fund LEI has a valid ISO 17442 check digit |
| DQ03 | funds | base currency is a supported ISO 4217 code |
| DQ04 | instruments | ISIN has a valid ISO 6166 check digit |
| DQ05 | instruments | asset class is EQUITY, BOND, FUND or DERIVATIVE |
| DQ06 | positions | no duplicate fund + ISIN + date |
| DQ07 | positions, transactions | fund exists (referential integrity) |
| DQ08 | positions, transactions | instrument exists (referential integrity) |
| DQ09 | positions | market value is numeric |
| DQ10 | positions | as-of date valid and not in the future |
| DQ11 | transactions | transaction ID is unique |
| DQ12 | transactions | quantity and price > 0 |
| DQ13 | transactions | side is BUY or SELL |
| DQ14 | transactions | trade date valid and not in the future |
| DQ15 | transactions | counterparty LEI check digit valid |

## How to run

```bash
pip install -r requirements.txt
python scripts/generate_sample_data.py        # writes data/raw/...
python run_pipeline.py --as-of 2026-12-12     # writes warehouse.db and output/<run_id>/
pytest -q                                      # 24 tests
```

## Project structure

```
config/customers/*.yaml   one mapping spec per customer
sql/schema.sql            warehouse tables, quarantine, audit log, recon results
src/regetl/checksums.py   ISIN (Luhn) and LEI (MOD 97-10) check digits
src/regetl/mapping.py     extract CSV/JSON + apply YAML mapping and transforms
src/regetl/quality.py     the 15 rules and quarantine logic
src/regetl/load.py        transactional load into SQLite
src/regetl/reconcile.py   10 source-to-database checks per customer
src/regetl/reports.py     AIFMD summary, exposure by asset class, MiFID extract
src/regetl/audit.py       audit log and SHA-256 manifest
src/regetl/pipeline.py    orchestration and CLI
tests/                    24 pytest tests
```

Tools: Python, pandas, SQL (SQLite), PyYAML, pytest.
