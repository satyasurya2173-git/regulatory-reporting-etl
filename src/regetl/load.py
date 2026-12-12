"""Load clean data and quarantined exceptions into SQLite."""
import sqlite3
from pathlib import Path

from .mapping import CANONICAL

SCHEMA = Path(__file__).resolve().parents[2] / "sql" / "schema.sql"


def connect(db_path):
    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA.read_text())
    return con


def load_customer(con, customer, clean, exceptions, run_id):
    """Full refresh of one customer's data inside a single transaction (all or nothing)."""
    with con:
        for entity, cols in CANONICAL.items():
            con.execute(f"DELETE FROM {entity} WHERE customer = ?", (customer,))
            df = clean[entity][["customer"] + cols]
            df = df.astype(object).where(df.notna(), None)
            placeholders = ",".join("?" * (len(cols) + 1))
            con.executemany(f"INSERT INTO {entity} VALUES ({placeholders})",
                            df.itertuples(index=False, name=None))
        if len(exceptions):
            rows = exceptions.assign(run_id=run_id)[
                ["run_id", "customer", "entity", "row_ref", "rule_id", "reason", "record_json"]]
            con.executemany("INSERT INTO dq_quarantine VALUES (?,?,?,?,?,?,?)",
                            rows.itertuples(index=False, name=None))
