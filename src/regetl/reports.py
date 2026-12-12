"""Regulatory-style outputs built from the clean warehouse tables."""
import pandas as pd


def aifmd_fund_summary(con, customer):
    """AIFMD-style summary per fund: NAV, long/short exposure, gross exposure and leverage.

    Exposure uses notional value for derivatives and market value for everything else.
    Gross method: add up the absolute size of every exposure, then divide by NAV.
    """
    pos = pd.read_sql_query("""
        SELECT p.fund_id, i.asset_class, p.market_value, p.notional_value
        FROM positions p JOIN instruments i ON i.customer = p.customer AND i.isin = p.isin
        WHERE p.customer = ?""", con, params=(customer,))
    funds = pd.read_sql_query(
        "SELECT fund_id, fund_name, lei, base_currency, nav FROM funds WHERE customer = ?",
        con, params=(customer,))
    is_deriv = pos["asset_class"] == "DERIVATIVE"
    pos["exposure"] = pos["market_value"].where(~is_deriv, pos["notional_value"])
    pos["long"] = pos["exposure"].clip(lower=0)
    pos["short"] = (-pos["exposure"]).clip(lower=0)
    agg = pos.groupby("fund_id").agg(positions=("exposure", "size"), long_exposure=("long", "sum"),
                                     short_exposure=("short", "sum")).reset_index()
    out = funds.merge(agg, on="fund_id", how="left").fillna(
        {"positions": 0, "long_exposure": 0.0, "short_exposure": 0.0})
    out["gross_exposure"] = out["long_exposure"] + out["short_exposure"]
    out["net_exposure"] = out["long_exposure"] - out["short_exposure"]
    money = ["nav", "long_exposure", "short_exposure", "gross_exposure", "net_exposure"]
    out[money] = out[money].round(2)
    out["gross_leverage"] = (out["gross_exposure"] / out["nav"]).round(4)
    return out


def exposure_by_asset_class(con, customer):
    return pd.read_sql_query("""
        SELECT p.fund_id, i.asset_class, COUNT(*) AS positions,
               ROUND(SUM(ABS(CASE WHEN i.asset_class='DERIVATIVE' THEN p.notional_value
                                  ELSE p.market_value END)), 2) AS gross_exposure
        FROM positions p JOIN instruments i ON i.customer = p.customer AND i.isin = p.isin
        WHERE p.customer = ? GROUP BY p.fund_id, i.asset_class ORDER BY p.fund_id, i.asset_class""",
        con, params=(customer,))


def mifid_transaction_extract(con, customer):
    """MiFID II-style transaction report fields (a simplified subset of RTS 22)."""
    return pd.read_sql_query("""
        SELECT t.txn_id            AS transaction_reference,
               f.lei               AS executing_entity_lei,
               t.isin              AS instrument_isin,
               t.trade_date        AS trading_date,
               CASE t.side WHEN 'BUY' THEN 'BUYI' ELSE 'SELL' END AS buy_sell_indicator,
               t.quantity, t.price, t.currency AS price_currency,
               ROUND(t.quantity * t.price, 2) AS notional_amount,
               t.venue_mic         AS venue,
               t.counterparty_lei
        FROM transactions t JOIN funds f ON f.customer = t.customer AND f.fund_id = t.fund_id
        WHERE t.customer = ? ORDER BY t.trade_date, t.txn_id""", con, params=(customer,))
