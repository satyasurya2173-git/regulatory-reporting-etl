import shutil
import sqlite3
from pathlib import Path

from regetl.audit import verify_manifest
from regetl.pipeline import run
from conftest import CONFIG_DIR, TODAY


def test_all_20_reconciliation_checks_pass(pipeline_run):
    con = sqlite3.connect(pipeline_run["db"])
    passed, total = con.execute("SELECT SUM(passed), COUNT(*) FROM recon_results WHERE run_id=?",
                                (pipeline_run["run_id"],)).fetchone()
    assert (passed, total) == (20, 20)


def test_every_source_row_is_loaded_or_quarantined(pipeline_run):
    for s in pipeline_run["summary"]:
        assert sum(s["rows_in"].values()) == sum(s["rows_loaded"].values()) + s["rows_quarantined"]


def test_reconciliation_detects_a_lost_row(pipeline_run, tmp_path):
    from regetl.mapping import load_config, to_canonical
    from regetl.reconcile import reconcile
    from regetl.reports import aifmd_fund_summary
    db = tmp_path / "copy.db"
    shutil.copy(pipeline_run["db"], db)                  # work on a copy, keep the original intact
    con = sqlite3.connect(db)
    with con:  # simulate a silent data loss after loading
        con.execute("DELETE FROM positions WHERE rowid = (SELECT MIN(rowid) FROM positions "
                    "WHERE customer = 'alpha_capital')")
    cfg = load_config(CONFIG_DIR / "alpha_capital.yaml")
    r = reconcile(con, pipeline_run["run_id"], "alpha_capital", to_canonical(cfg),
                  aifmd_fund_summary(con, "alpha_capital")).set_index("check_id")
    assert r.loc["R03", "passed"] == 0                   # row count no longer adds up
    assert r.loc["R05", "passed"] == 0                   # nor does the market value total


def test_manifest_hashes_match_and_detect_tampering(tmp_path):
    run_id, run_dir, _ = run(CONFIG_DIR, tmp_path / "w.db", tmp_path / "out", TODAY)
    manifest = Path(run_dir) / "manifest.json"
    assert verify_manifest(manifest) == []
    target = Path(run_dir) / "alpha_capital" / "mifid_transactions.csv"
    target.write_text(target.read_text() + "tampered\n")
    assert any("mifid_transactions.csv" in p for p in verify_manifest(manifest))


def test_rerun_is_idempotent(tmp_path):
    db = tmp_path / "w.db"
    run(CONFIG_DIR, db, tmp_path / "o1", TODAY)
    first = sqlite3.connect(db).execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
    run(CONFIG_DIR, db, tmp_path / "o2", TODAY)
    assert sqlite3.connect(db).execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == first


def test_audit_log_records_every_step(pipeline_run):
    con = sqlite3.connect(pipeline_run["db"])
    steps = {r[0] for r in con.execute("SELECT step FROM audit_log WHERE run_id=?",
                                       (pipeline_run["run_id"],))}
    assert {"run_start", "extract_map", "quality", "load", "reconcile", "run_end"} <= steps
