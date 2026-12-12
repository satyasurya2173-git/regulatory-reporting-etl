"""Source-to-database reconciliation: 10 checks per customer, run after every load.

Principle: everything that came in must be either loaded or quarantined - nothing lost,
nothing invented.
"""
import json

import pandas as pd

TOL = 0.01   # cents tolerance for money totals


def _scalar(con, sql, params=()):
    return con.execute(sql, params).fetchone()[0] or 0


def _quarantined(con, run_id, customer, entity):
    """Distinct quarantined rows (a row that failed 2 rules is still 1 row)."""
    rows = con.execute(
        "SELECT row_ref, MIN(record_json) FROM dq_quarantine "
        "WHERE run_id=? AND customer=? AND entity=? GROUP BY row_ref",
        (run_id, customer, entity)).fetchall()
    return [json.loads(r[1]) for r in rows]


def _num(x):
    v = pd.to_numeric(x, errors="coerce")
    return 0.0 if pd.isna(v) else float(v)


def reconcile(con, run_id, customer, canonical, report):
    checks = []

    def add(cid, desc, expected, actual, tol=0.0):
        checks.append({"run_id": run_id, "customer": customer, "check_id": cid,
                       "description": desc, "expected": float(expected), "actual": float(actual),
                       "passed": int(abs(expected - actual) <= tol)})

    for i, entity in enumerate(["funds", "instruments", "positions", "transactions"], start=1):
        loaded = _scalar(con, f"SELECT COUNT(*) FROM {entity} WHERE customer=?", (customer,))
        quarantined = len(_quarantined(con, run_id, customer, entity))
        add(f"R{i:02d}", f"{entity}: source rows = loaded + quarantined",
            len(canonical[entity]), loaded + quarantined)

    src_mv = canonical["positions"]["market_value"].map(_num).sum()
    db_mv = _scalar(con, "SELECT SUM(market_value) FROM positions WHERE customer=?", (customer,))
    q_mv = sum(_num(r.get("market_value")) for r in _quarantined(con, run_id, customer, "positions"))
    add("R05", "positions: market value total = loaded + quarantined", src_mv, db_mv + q_mv, TOL)

    t = canonical["transactions"]
    src_notional = (t["quantity"].map(_num) * t["price"].map(_num)).sum()
    db_notional = _scalar(con, "SELECT SUM(quantity*price) FROM transactions WHERE customer=?",
                          (customer,))
    q_notional = sum(_num(r.get("quantity")) * _num(r.get("price"))
                     for r in _quarantined(con, run_id, customer, "transactions"))
    add("R06", "transactions: notional total = loaded + quarantined",
        src_notional, db_notional + q_notional, TOL)

    orphans_fund = _scalar(con, """
        SELECT COUNT(*) FROM (SELECT fund_id FROM positions WHERE customer=:c
                              UNION ALL SELECT fund_id FROM transactions WHERE customer=:c) x
        WHERE fund_id NOT IN (SELECT fund_id FROM funds WHERE customer=:c)""", {"c": customer})
    add("R07", "no loaded position/transaction points to a missing fund", 0, orphans_fund)

    orphans_isin = _scalar(con, """
        SELECT COUNT(*) FROM (SELECT isin FROM positions WHERE customer=:c
                              UNION ALL SELECT isin FROM transactions WHERE customer=:c) x
        WHERE isin NOT IN (SELECT isin FROM instruments WHERE customer=:c)""", {"c": customer})
    add("R08", "no loaded position/transaction points to a missing instrument", 0, orphans_isin)

    dupes = _scalar(con, """SELECT COUNT(*) - COUNT(DISTINCT fund_id||'|'||isin||'|'||as_of_date)
                            FROM positions WHERE customer=?""", (customer,))
    add("R09", "no duplicate position keys in the database", 0, dupes)

    db_nav = _scalar(con, "SELECT SUM(nav) FROM funds WHERE customer=?", (customer,))
    add("R10", "AIFMD report NAV total = funds table NAV total", db_nav, report["nav"].sum(), TOL)

    return pd.DataFrame(checks)
