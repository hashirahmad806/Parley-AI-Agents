"""Write the API's OpenAPI schema: python -m parley.export_openapi openapi.json"""

import json
import sys
from pathlib import Path

from parley.api.app import create_app

if __name__ == "__main__":
    Path(sys.argv[1]).write_text(json.dumps(create_app().openapi(), indent=2), encoding="utf-8")
