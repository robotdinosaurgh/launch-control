"""Write docs/openapi.json, the API contract that client types are generated from (D-036).

Run after changing a route, a request model or a response model:
    .venv\\Scripts\\python.exe scripts\\export_openapi.py
A test fails when the file is out of date."""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
TARGET = ROOT / "docs" / "openapi.json"


def document():
    sys.path.insert(0, str(ROOT))
    from launch_control.api.app import app

    return json.dumps(app.openapi(), indent=2, ensure_ascii=False, sort_keys=True) + "\n"


if __name__ == "__main__":
    TARGET.write_text(document(), encoding="utf-8", newline="\n")
    print(f"Wrote {TARGET.relative_to(ROOT)}")
