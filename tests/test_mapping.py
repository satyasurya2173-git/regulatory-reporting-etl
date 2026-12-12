import pandas as pd

from regetl.mapping import CANONICAL, TRANSFORMS, to_canonical


def test_csv_and_json_feeds_produce_the_same_canonical_columns(alpha_cfg, beacon_cfg):
    a, b = to_canonical(alpha_cfg), to_canonical(beacon_cfg)
    for entity, cols in CANONICAL.items():
        assert list(a[entity].columns) == ["customer", "_row"] + cols
        assert list(b[entity].columns) == ["customer", "_row"] + cols


def test_uk_dates_and_side_codes_are_standardised(alpha_cfg):
    t = to_canonical(alpha_cfg)["transactions"]
    assert t["trade_date"].dropna().str.match(r"^\d{4}-\d{2}-\d{2}$").all()
    assert set(t["side"]) <= {"BUY", "SELL", "X"}      # "X" is a planted error, caught by DQ13


def test_nested_json_child_records_get_parent_fund_id(beacon_cfg):
    pos = to_canonical(beacon_cfg)["positions"]
    assert pos["fund_id"].isin(["BCN-EQ", "BCN-FI", "BCN-MA", "", "BCN-XX"]).all()
    assert pos["market_value"].notna().all()


def test_number_transform_handles_thousands_separators_and_junk():
    assert TRANSFORMS["number"]("1,234.50") == 1234.5
    assert TRANSFORMS["number"]("N/A") is None


def test_date_transform_rejects_impossible_dates():
    assert TRANSFORMS["date"]("2026-11-31") is None
    assert TRANSFORMS["date"]("30/11/2026", format="%d/%m/%Y") == "2026-11-30"
