"""Create synthetic raw feeds for two fictional customers, with deliberate data errors.

alpha_capital -> four CSV files, UK-style dates, codes like "B"/"S"
beacon_funds  -> one nested JSON extract, ISO dates, "Buy"/"Sell"
"""
import csv
import json
import random
import string
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from regetl.checksums import isin_check_digit, lei_check_digits  # noqa: E402

rng = random.Random(2026)
AS_OF = "2026-11-30"
VENUES = ["XDUB", "XLON", "XETR", "XPAR", "XNYS"]
TYPES = ["Equity"] * 5 + ["Bond"] * 3 + ["Fund", "Future"]


def make_isin(country):
    body = country + "".join(rng.choices(string.ascii_uppercase + string.digits, k=9))
    return body + isin_check_digit(body)


def make_lei():
    body = "".join(rng.choices(string.ascii_uppercase + string.digits, k=4)) + "00" + \
           "".join(rng.choices(string.ascii_uppercase + string.digits, k=12))
    return body + lei_check_digits(body)


def corrupt(code):
    """Change the last digit so the check digit no longer matches."""
    return code[:-1] + str((int(code[-1]) + 1) % 10)


def make_instruments(n, countries):
    out = []
    for i in range(n):
        t = rng.choice(TYPES)
        out.append({"isin": make_isin(rng.choice(countries)), "name": f"{t} Security {i + 1:03d}",
                    "type": t, "ccy": rng.choice(["EUR", "EUR", "USD", "GBP"])})
    return out


def make_positions(fund_id, instruments, k):
    rows = []
    for ins in rng.sample(instruments, k):
        qty = rng.randint(100, 20000) * (-1 if rng.random() < 0.12 else 1)   # some short positions
        price = round(rng.uniform(5, 250), 2)
        notional = round(abs(qty) * price * rng.uniform(3, 8), 2) * (1 if qty > 0 else -1) \
            if ins["type"] == "Future" else None
        rows.append({"fund": fund_id, "isin": ins["isin"], "qty": qty,
                     "mv": round(qty * price, 2), "notional": notional, "ccy": ins["ccy"]})
    return rows


def make_trades(prefix, fund_id, instruments, k, counterparties):
    rows = []
    for _ in range(k):
        ins = rng.choice(instruments)
        rows.append({"id": f"{prefix}{rng.randint(100000, 999999)}", "fund": fund_id,
                     "isin": ins["isin"], "day": rng.randint(2, 28), "side": rng.choice("BS"),
                     "qty": rng.randint(10, 5000), "price": round(rng.uniform(5, 250), 2),
                     "ccy": ins["ccy"], "venue": rng.choice(VENUES), "cpty": rng.choice(counterparties)})
    return rows


def nav_for(positions):
    return round(sum(abs(p["mv"]) for p in positions if p["notional"] is None) * 1.03, 2)


def write_csv(path, header, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def alpha_capital():
    out = ROOT / "data" / "raw" / "alpha_capital"
    out.mkdir(parents=True, exist_ok=True)
    instruments = make_instruments(30, ["IE", "GB", "DE", "US"])
    cptys = [make_lei() for _ in range(6)]
    funds = [{"id": f"ALP{i}", "name": f"Alpha {n} Fund", "lei": make_lei()}
             for i, n in enumerate(["Growth", "Income", "Global Macro", "Credit"], start=1)]
    funds[3]["lei"] = corrupt(funds[3]["lei"])                       # DQ02 bad fund LEI
    bad_isin = dict(instruments[0]); instruments[0]["isin"] = corrupt(instruments[0]["isin"])  # DQ04
    instruments[1]["type"] = "Warrant"                               # DQ05 unknown asset class

    positions, trades = [], []
    for f in funds:
        ps = make_positions(f["id"], instruments, 24 if f["id"] != "ALP4" else 3)
        f["nav"] = nav_for(ps)
        positions += ps
        trades += make_trades("AT", f["id"], instruments, 70 if f["id"] != "ALP4" else 2, cptys)
    positions.append(dict(positions[5]))                             # DQ06 duplicate position
    positions[10]["mv"] = "N/A"                                      # DQ09 non-numeric value
    pos_dates = ["30/11/2026"] * len(positions)
    pos_dates[12] = "30/11/2027"                                     # DQ10 future date
    trades.append(dict(trades[3]))                                   # DQ11 duplicate trade id
    trades[7]["qty"] = -50                                           # DQ12 negative quantity
    trades[9]["side"] = "X"                                          # DQ13 invalid side
    trades[11]["cpty"] = corrupt(trades[11]["cpty"])                 # DQ15 bad counterparty LEI
    _ = bad_isin

    write_csv(out / "funds.csv", ["Fund Code", "Fund Name", "LEI Code", "Base Ccy", "NAV (Base)"],
              [[f["id"], f["name"], f["lei"], "EUR", f"{f['nav']:,.2f}"] for f in funds])
    write_csv(out / "instruments.csv", ["ISIN Code", "Security Description", "Asset Type", "Ccy"],
              [[i["isin"], i["name"], i["type"], i["ccy"]] for i in instruments])
    write_csv(out / "positions.csv",
              ["Fund Code", "ISIN Code", "Position Date", "Qty", "Market Value", "Notional", "Ccy"],
              [[p["fund"], p["isin"], d, p["qty"],
                p["mv"] if isinstance(p["mv"], str) else f"{p['mv']:,.2f}",
                "" if p["notional"] is None else f"{p['notional']:,.2f}", p["ccy"]]
               for p, d in zip(positions, pos_dates)])
    write_csv(out / "transactions.csv",
              ["Trade Ref", "Fund Code", "ISIN Code", "Trade Date", "B/S", "Qty", "Price", "Ccy",
               "Venue", "Counterparty LEI"],
              [[t["id"], t["fund"], t["isin"], f"{t['day']:02d}/11/2026", t["side"], t["qty"],
                t["price"], t["ccy"], t["venue"], t["cpty"]] for t in trades])


def beacon_funds():
    out = ROOT / "data" / "raw" / "beacon_funds"
    out.mkdir(parents=True, exist_ok=True)
    instruments = make_instruments(25, ["FR", "DE", "IE", "NL"])
    cptys = [make_lei() for _ in range(5)]
    specs = [("BCN-EQ", "Beacon European Equity", "EUR"), ("BCN-FI", "Beacon Fixed Income", "EUR"),
             ("BCN-MA", "Beacon Multi-Asset", "EUR"), ("", "Beacon Unnamed Sleeve", "EUR"),  # DQ01
             ("BCN-XX", "Beacon Legacy Fund", "EURO")]                                     # DQ03
    funds = []
    for fid, name, ccy in specs:
        small = fid in ("", "BCN-XX")
        ps = make_positions(fid, instruments, 2 if small else 20)
        ts = make_trades("BT", fid, instruments, 1 if small else 60, cptys)
        funds.append({"id": fid, "name": name, "legalEntityId": make_lei(), "baseCcy": ccy,
                      "nav": {"amount": nav_for(ps), "ccy": ccy},
                      "holdings": [{"security": {"isin": p["isin"]}, "asOf": AS_OF, "units": p["qty"],
                                    "marketValue": {"amount": p["mv"], "ccy": p["ccy"]},
                                    "notional": p["notional"]} for p in ps],
                      "trades": [{"tradeId": t["id"], "isin": t["isin"],
                                  "tradeDate": f"2026-11-{t['day']:02d}",
                                  "direction": "Buy" if t["side"] == "B" else "Sell",
                                  "units": t["qty"], "price": {"amount": t["price"], "ccy": t["ccy"]},
                                  "venueMic": t["venue"],
                                  "counterparty": {"lei": t["cpty"], "name": "Broker"}} for t in ts]})
    funds[0]["holdings"][4]["security"]["isin"] = make_isin("LU")   # DQ08 ISIN not in reference data
    funds[1]["trades"][2]["tradeDate"] = "2027-01-15"                # DQ14 future trade date
    funds[2]["trades"][5]["tradeDate"] = "2026-11-31"                # DQ14 impossible date
    extract = {"provider": "Beacon Funds Admin", "extractDate": AS_OF,
               "securities": [{"isin": i["isin"], "description": i["name"], "type": i["type"].lower(),
                               "currency": i["ccy"]} for i in instruments],
               "funds": funds}
    (out / "beacon_extract.json").write_text(json.dumps(extract, indent=2))


if __name__ == "__main__":
    alpha_capital()
    beacon_funds()
    print("Sample feeds written to data/raw/")
