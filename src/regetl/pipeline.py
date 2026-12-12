"""Run the whole pipeline: extract -> map -> validate -> load -> reconcile -> report -> manifest."""
import argparse
from datetime import date
from pathlib import Path

from . import audit, reports
from .load import connect, load_customer
from .mapping import ENTITIES, load_config, to_canonical
from .quality import run_quality
from .reconcile import reconcile

ROOT = Path(__file__).resolve().parents[2]


def source_files(cfg):
    base = Path(cfg["_path"]).parent / cfg["source_dir"]
    if cfg["format"] == "json":
        return [base / cfg["file"]]
    return [base / cfg["entities"][e]["file"] for e in ENTITIES]


def run_customer(con, cfg, run_id, run_dir, today=None):
    customer = cfg["customer"]
    audit.log(con, run_id, "extract_map", f"format={cfg['format']}", customer)
    canonical = to_canonical(cfg)

    clean, exceptions = run_quality(canonical, today=today)
    audit.log(con, run_id, "quality", f"{len(exceptions)} rule failures", customer)

    load_customer(con, customer, clean, exceptions, run_id)
    audit.log(con, run_id, "load", {e: len(clean[e]) for e in ENTITIES}, customer)

    out = Path(run_dir) / customer
    out.mkdir(parents=True, exist_ok=True)
    summary = reports.aifmd_fund_summary(con, customer)
    files = {
        "aifmd_fund_summary.csv": summary,
        "aifmd_exposure_by_asset_class.csv": reports.exposure_by_asset_class(con, customer),
        "mifid_transactions.csv": reports.mifid_transaction_extract(con, customer),
        "dq_exceptions.csv": exceptions.drop(columns=["record_json"], errors="ignore"),
    }

    recon = reconcile(con, run_id, customer, canonical, summary)
    with con:
        con.executemany("INSERT INTO recon_results VALUES (?,?,?,?,?,?,?)",
                        recon.itertuples(index=False, name=None))
    files["recon_results.csv"] = recon
    audit.log(con, run_id, "reconcile", f"{recon.passed.sum()}/{len(recon)} passed", customer)

    for name, df in files.items():
        df.to_csv(out / name, index=False)
    return {
        "customer": customer,
        "rows_in": {e: len(canonical[e]) for e in ENTITIES},
        "rows_loaded": {e: len(clean[e]) for e in ENTITIES},
        "rows_quarantined": int(exceptions["row_ref"].nunique()) if len(exceptions) else 0,
        "recon_passed": int(recon.passed.sum()), "recon_total": len(recon),
        "outputs": [out / n for n in files], "inputs": source_files(cfg) + [Path(cfg["_path"])],
    }


def run(config_dir=ROOT / "config" / "customers", db_path=ROOT / "warehouse.db",
        output_dir=ROOT / "output", today=None):
    run_id = audit.new_run_id()
    run_dir = Path(output_dir) / run_id
    con = connect(db_path)
    audit.log(con, run_id, "run_start")
    results = [run_customer(con, load_config(p), run_id, run_dir, today)
               for p in sorted(Path(config_dir).glob("*.yaml"))]
    summary = [{k: v for k, v in r.items() if k not in ("outputs", "inputs")} for r in results]
    manifest = audit.write_manifest(run_dir, run_id,
                                    inputs=[p for r in results for p in r["inputs"]],
                                    outputs=[p for r in results for p in r["outputs"]],
                                    summary=summary)
    audit.log(con, run_id, "run_end", f"manifest={manifest.name}")
    con.close()
    return run_id, run_dir, summary


def main():
    ap = argparse.ArgumentParser(description="Regulatory reporting ETL pipeline")
    ap.add_argument("--config-dir", default=ROOT / "config" / "customers")
    ap.add_argument("--db", default=ROOT / "warehouse.db")
    ap.add_argument("--output", default=ROOT / "output")
    ap.add_argument("--as-of", help="treat this date as 'today' (YYYY-MM-DD)")
    a = ap.parse_args()
    today = date.fromisoformat(a.as_of) if a.as_of else None
    run_id, run_dir, summary = run(a.config_dir, a.db, a.output, today)
    print(f"Run {run_id} -> {run_dir}")
    for s in summary:
        print(f"  {s['customer']:<14} in={sum(s['rows_in'].values()):>4}  "
              f"loaded={sum(s['rows_loaded'].values()):>4}  quarantined={s['rows_quarantined']:>3}  "
              f"recon {s['recon_passed']}/{s['recon_total']}")


if __name__ == "__main__":
    main()
