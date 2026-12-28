"""Vercel serves the ready-made `app` in main.py."""

import runpy
from pathlib import Path

from fastapi.testclient import TestClient


def test_main_py_holds_a_working_app():
    app = runpy.run_path(str(Path(__file__).parents[1] / "main.py"))["app"]
    with TestClient(app) as client:
        assert client.get("/api/health").json()["status"] == "ok"
