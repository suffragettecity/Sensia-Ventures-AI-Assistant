"""for testing"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_app_runs(monkeypatch):
    from src import config as C
    if not (ROOT / C.RESULTS_PATH).exists():
        pytest.skip("data files not in data/raw/")
    monkeypatch.chdir(ROOT)
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=90).run()
    assert not at.exception, at.exception
    assert len(at.metric) == 5
