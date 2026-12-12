"""Turn any customer's feed into the canonical data model, driven only by a YAML spec.

Adding a new customer = writing one YAML file. No Python changes.
"""
import json
from datetime import datetime
from pathlib import Path

import pandas as pd
import yaml

ENTITIES = ["funds", "instruments", "positions", "transactions"]

CANONICAL = {
    "funds": ["fund_id", "fund_name", "lei", "base_currency", "nav"],
    "instruments": ["isin", "instrument_name", "asset_class", "currency"],
    "positions": ["fund_id", "isin", "as_of_date", "quantity", "market_value",
                  "notional_value", "currency"],
    "transactions": ["txn_id", "fund_id", "isin", "trade_date", "side", "quantity",
                     "price", "currency", "venue_mic", "counterparty_lei"],
}


def load_config(path):
    cfg = yaml.safe_load(Path(path).read_text())
    cfg["_path"] = str(path)
    return cfg


# ---------- transforms: small, named, reusable cleaning steps -----------------
def _number(v):
    if v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip() == "":
        return None
    try:
        return float(str(v).replace(",", "").strip())
    except ValueError:
        return None          # unparseable -> null, the quality rules will catch it


def _date(v, fmt="%Y-%m-%d"):
    try:
        return datetime.strptime(str(v).strip(), fmt).date().isoformat()
    except ValueError:
        return None


TRANSFORMS = {
    "strip": lambda v, **_: str(v).strip() if v is not None else None,
    "upper": lambda v, **_: str(v).strip().upper() if v is not None else None,
    "number": lambda v, **_: _number(v),
    "date": lambda v, format="%Y-%m-%d", **_: _date(v, format),
    "map": lambda v, values=None, **_: (values or {}).get(str(v).strip(), str(v).strip()),
}


def extract(cfg, entity):
    """Read the raw records for one entity into a DataFrame (one row per source record)."""
    spec = cfg["entities"][entity]
    base = Path(cfg["_path"]).parent / cfg["source_dir"]
    if cfg["format"] == "csv":
        raw = pd.read_csv(base / spec["file"], dtype=str, keep_default_na=False)
    elif cfg["format"] == "json":
        data = json.loads((base / cfg["file"]).read_text())
        raw = pd.json_normalize(data, record_path=spec["record_path"],
                                meta=spec.get("meta", []), sep=".")
    else:
        raise ValueError(f"unsupported format {cfg['format']}")
    raw = raw.reset_index(drop=True)
    raw["_row"] = [f"{entity}:{i + 1}" for i in range(len(raw))]   # traceable row reference
    return raw


def apply_mapping(raw, cfg, entity):
    """Map source columns to canonical columns, applying the transforms in the spec."""
    fields = cfg["entities"][entity]["fields"]
    out = pd.DataFrame({"_row": raw["_row"]})
    for target in CANONICAL[entity]:
        spec = fields.get(target)
        if spec is None:                       # field not supplied by this customer
            out[target] = None
            continue
        if isinstance(spec, str):              # short form: just a source column name
            spec = {"source": spec}
        if "constant" in spec:
            out[target] = spec["constant"]
            continue
        values = raw[spec["source"]] if spec["source"] in raw else pd.Series([None] * len(raw))
        for step in spec.get("transform", []):
            name, args = (step, {}) if isinstance(step, str) else next(iter(step.items()))
            values = values.map(lambda v, n=name, a=args: TRANSFORMS[n](v, **(a or {})))
        out[target] = values.values
    out.insert(0, "customer", cfg["customer"])
    return out


def to_canonical(cfg):
    """Return {entity: canonical DataFrame} for one customer."""
    return {e: apply_mapping(extract(cfg, e), cfg, e) for e in ENTITIES}
