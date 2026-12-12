import pandas as pd


def _read(pipeline_run, customer, name):
    return pd.read_csv(pipeline_run["run_dir"] / customer / name)


def test_gross_leverage_equals_gross_exposure_over_nav(pipeline_run):
    s = _read(pipeline_run, "alpha_capital", "aifmd_fund_summary.csv")
    assert ((s["gross_exposure"] / s["nav"] - s["gross_leverage"]).abs() < 0.001).all()
    assert ((s["gross_exposure"] - s["long_exposure"] - s["short_exposure"]).abs() <= 0.02).all()


def test_mifid_extract_uses_regulatory_codes_and_valid_leis(pipeline_run):
    from regetl.checksums import is_valid_lei
    m = _read(pipeline_run, "beacon_funds", "mifid_transactions.csv")
    assert set(m["buy_sell_indicator"]) <= {"BUYI", "SELL"}
    assert m["executing_entity_lei"].map(is_valid_lei).all()
    assert m["counterparty_lei"].map(is_valid_lei).all()


def test_only_clean_funds_appear_in_aifmd_report(pipeline_run):
    s = _read(pipeline_run, "beacon_funds", "aifmd_fund_summary.csv")
    assert set(s["fund_id"]) == {"BCN-EQ", "BCN-FI", "BCN-MA"}


def test_exposure_by_asset_class_sums_to_fund_gross_exposure(pipeline_run):
    s = _read(pipeline_run, "alpha_capital", "aifmd_fund_summary.csv").set_index("fund_id")
    e = _read(pipeline_run, "alpha_capital", "aifmd_exposure_by_asset_class.csv")
    totals = e.groupby("fund_id")["gross_exposure"].sum()
    assert ((totals - s["gross_exposure"]).abs() < 1).all()
