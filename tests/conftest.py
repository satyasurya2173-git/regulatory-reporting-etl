import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from regetl.mapping import load_config, to_canonical  # noqa: E402
from regetl.pipeline import run  # noqa: E402

TODAY = date(2026, 12, 12)
CONFIG_DIR = ROOT / "config" / "customers"


@pytest.fixture(scope="session")
def alpha_cfg():
    return load_config(CONFIG_DIR / "alpha_capital.yaml")


@pytest.fixture(scope="session")
def beacon_cfg():
    return load_config(CONFIG_DIR / "beacon_funds.yaml")


@pytest.fixture(scope="session")
def pipeline_run(tmp_path_factory):
    """Run the full pipeline once into a temporary folder; many tests inspect the result."""
    tmp = tmp_path_factory.mktemp("run")
    run_id, run_dir, summary = run(CONFIG_DIR, tmp / "test.db", tmp / "output", TODAY)
    return {"run_id": run_id, "run_dir": run_dir, "summary": summary, "db": tmp / "test.db"}
