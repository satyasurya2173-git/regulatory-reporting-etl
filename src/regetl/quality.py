"""15 data-quality rules. Rows that fail any rule are quarantined with the reason, not loaded."""
from dataclasses import dataclass
from datetime import date
from typing import Callable

import pandas as pd

from .checksums import is_valid_isin, is_valid_lei

CURRENCIES = {"EUR", "USD", "GBP", "CHF", "JPY"}
ASSET_CLASSES = {"EQUITY", "BOND", "FUND", "DERIVATIVE"}


@dataclass
class Rule:
    rule_id: str
    entity: str
    description: str
    check: Callable   # (df, ctx) -> boolean Series, True = row passes


def _not_blank(s):
    return s.notna() & (s.astype(str).str.strip() != "") & (s.astype(str) != "None")


def _not_future(s, ctx):
    d = pd.to_datetime(s, errors="coerce")
    return d.notna() & (d.dt.date <= ctx["today"])


def _first_occurrence(df, cols):
    return ~df.duplicated(subset=cols, keep="first")


RULES = [
    Rule("DQ01", "funds", "fund_id is present", lambda df, c: _not_blank(df["fund_id"])),
    Rule("DQ02", "funds", "fund LEI has a valid ISO 17442 check digit",
         lambda df, c: df["lei"].map(is_valid_lei)),
    Rule("DQ03", "funds", "base currency is a supported ISO 4217 code",
         lambda df, c: df["base_currency"].isin(CURRENCIES)),
    Rule("DQ04", "instruments", "ISIN has a valid ISO 6166 check digit",
         lambda df, c: df["isin"].map(is_valid_isin)),
    Rule("DQ05", "instruments", "asset class is one of EQUITY, BOND, FUND, DERIVATIVE",
         lambda df, c: df["asset_class"].isin(ASSET_CLASSES)),
    Rule("DQ06", "positions", "no duplicate position for the same fund, ISIN and date",
         lambda df, c: _first_occurrence(df, ["fund_id", "isin", "as_of_date"])),
    Rule("DQ07", "positions,transactions", "fund_id exists in the clean funds table",
         lambda df, c: df["fund_id"].isin(c["fund_ids"])),
    Rule("DQ08", "positions,transactions", "ISIN exists in the clean instruments table",
         lambda df, c: df["isin"].isin(c["isins"])),
    Rule("DQ09", "positions", "market value is a number",
         lambda df, c: pd.to_numeric(df["market_value"], errors="coerce").notna()),
    Rule("DQ10", "positions", "as-of date is a valid date and not in the future",
         lambda df, c: _not_future(df["as_of_date"], c)),
    Rule("DQ11", "transactions", "transaction ID is unique",
         lambda df, c: _first_occurrence(df, ["txn_id"])),
    Rule("DQ12", "transactions", "quantity and price are greater than zero",
         lambda df, c: (pd.to_numeric(df["quantity"], errors="coerce") > 0)
                       & (pd.to_numeric(df["price"], errors="coerce") > 0)),
    Rule("DQ13", "transactions", "side is BUY or SELL",
         lambda df, c: df["side"].isin({"BUY", "SELL"})),
    Rule("DQ14", "transactions", "trade date is a valid date and not in the future",
         lambda df, c: _not_future(df["trade_date"], c)),
    Rule("DQ15", "transactions", "counterparty LEI has a valid ISO 17442 check digit",
         lambda df, c: df["counterparty_lei"].map(is_valid_lei)),
]


def rules_for(entity):
    return [r for r in RULES if entity in r.entity.split(",")]


def validate(df, entity, ctx):
    """Split df into (clean rows, exceptions). One exception row per failed rule."""
    failed = pd.Series(False, index=df.index)
    exceptions = []
    for rule in rules_for(entity):
        ok = rule.check(df, ctx).fillna(False).astype(bool)
        for idx in df.index[~ok]:
            exceptions.append({"customer": df.at[idx, "customer"], "entity": entity,
                               "row_ref": df.at[idx, "_row"], "rule_id": rule.rule_id,
                               "reason": rule.description,
                               "record_json": df.loc[idx].drop("_row").to_json()})
        failed |= ~ok
    return df[~failed].copy(), pd.DataFrame(exceptions)


def run_quality(canonical, today=None):
    """Validate entities in dependency order: reference data first, then what refers to it."""
    ctx = {"today": today or date.today()}
    clean, exceptions = {}, []
    for entity in ["funds", "instruments", "positions", "transactions"]:
        clean[entity], exc = validate(canonical[entity], entity, ctx)
        exceptions.append(exc)
        if entity == "funds":
            ctx["fund_ids"] = set(clean["funds"]["fund_id"])
        if entity == "instruments":
            ctx["isins"] = set(clean["instruments"]["isin"])
    return clean, pd.concat(exceptions, ignore_index=True)
