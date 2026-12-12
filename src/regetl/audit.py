"""Audit trail (step-by-step log in the database) and a SHA-256 manifest for each run."""
import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _rel(p):
    """Store paths relative to the project so the manifest still works after a git clone."""
    p = Path(p).resolve()
    try:
        return p.relative_to(ROOT).as_posix()
    except ValueError:
        return str(p)


def _abs(p):
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


def new_run_id():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]


def log(con, run_id, step, detail="", customer=None):
    with con:
        con.execute("INSERT INTO audit_log VALUES (?,?,?,?,?)",
                    (run_id, datetime.now(timezone.utc).isoformat(), customer, step, str(detail)))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def write_manifest(run_dir, run_id, inputs, outputs, summary):
    """Record a fingerprint of every input and output so the run can be proven later."""
    def entry(p):
        p = Path(p)
        return {"path": _rel(p), "bytes": p.stat().st_size, "sha256": sha256_file(p)}

    manifest = {"run_id": run_id, "created_utc": datetime.now(timezone.utc).isoformat(),
                "inputs": [entry(p) for p in sorted(inputs)],
                "outputs": [entry(p) for p in sorted(outputs)],
                "summary": summary}
    path = Path(run_dir) / "manifest.json"
    path.write_text(json.dumps(manifest, indent=2))
    return path


def verify_manifest(manifest_path):
    """Re-hash every file; returns the list of files whose contents changed."""
    m = json.loads(Path(manifest_path).read_text())
    return [e["path"] for e in m["inputs"] + m["outputs"] if sha256_file(_abs(e["path"])) != e["sha256"]]
