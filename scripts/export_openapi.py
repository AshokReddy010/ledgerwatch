"""Write the console API's OpenAPI schema to web/openapi.json, from which the web app's types are generated.

    python scripts/export_openapi.py && (cd web && npm run gen:api)
CI runs both and fails if either file changes, so the committed schema, types and API never drift apart.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.main import create_app  # noqa: E402
from app.settings import Settings  # noqa: E402

schema = create_app(Settings(secret_key="schema-export-only-" + "x" * 32)).openapi()
(ROOT / "web" / "openapi.json").write_text(json.dumps(schema, indent=1) + "\n")
print(f"web/openapi.json: {len(schema['paths'])} paths")
