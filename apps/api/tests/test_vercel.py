"""Vercel serves the ready-made `app` in main.py."""

import runpy
from pathlib import Path

from fastapi.testclient import TestClient

from parley.settings import Settings


def test_main_py_holds_a_working_app():
    app = runpy.run_path(str(Path(__file__).parents[1] / "main.py"))["app"]
    with TestClient(app) as client:
        assert client.get("/api/health").json()["status"] == "ok"


def test_on_vercel_nothing_is_written_to_the_read_only_disk(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("PARLEY_DEALS_DB", raising=False)
    assert Settings.from_env().deals_db == ""
