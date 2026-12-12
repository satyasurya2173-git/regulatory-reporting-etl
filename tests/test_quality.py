from datetime import date

import pandas as pd

from regetl.quality import RULES, run_quality, validate
from regetl.mapping import to_canonical

TODAY = date(2026, 12, 12)


def test_there_are_exactly_15_rules_with_unique_ids():
    assert len(RULES) == 15
    assert len({r.rule_id for r in RULES}) == 15


def test_every_rule_catches_its_planted_error(alpha_cfg, beacon_cfg):
    hit = set()
    for cfg in (alpha_cfg, beacon_cfg):
        _, exc = run_quality(to_canonical(cfg), today=TODAY)
        hit |= set(exc["rule_id"])
    assert hit == {r.rule_id for r in RULES}


def test_duplicate_transaction_keeps_first_and_quarantines_second():
    df = pd.DataFrame({"customer": "t", "_row": ["r1", "r2"], "txn_id": ["T1", "T1"],
                       "fund_id": "F", "isin": "US0378331005", "trade_date": "2026-11-02",
                       "side": "BUY", "quantity": 1.0, "price": 1.0, "currency": "EUR",
                       "venue_mic": "XDUB", "counterparty_lei": "5493001KJTIIGC8Y1R12"})
    ctx = {"today": TODAY, "fund_ids": {"F"}, "isins": {"US0378331005"}}
    clean, exc = validate(df, "transactions", ctx)
    assert list(clean["_row"]) == ["r1"]
    assert "DQ11" in set(exc[exc.row_ref == "r2"]["rule_id"])


def test_quarantine_cascades_to_children_of_a_bad_fund(alpha_cfg):
    clean, exc = run_quality(to_canonical(alpha_cfg), today=TODAY)
    assert "ALP4" not in set(clean["funds"]["fund_id"])          # bad LEI
    assert "ALP4" not in set(clean["positions"]["fund_id"])      # its positions held back too
    assert (exc[exc.rule_id == "DQ07"]["record_json"].str.contains("ALP4")).all()
