"""Vercel's entry point. Locally the server is started with --factory instead (see README)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))  # works whether or not the package is installed

from parley.api.app import create_app

app = create_app()
