"""Guards the public HTTP contract while the data layer is refactored.

The committed snapshot is FastAPI's generated OpenAPI document: every route, method,
parameter and request/response schema. An accidental change (renamed field, dropped route,
different status) fails here; an intended one is accepted by regenerating:

    UPDATE_SNAPSHOTS=1 uv run pytest tests/test_api_contract.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from main import app

SNAPSHOT = Path(__file__).parent / "snapshots" / "openapi.json"


def _render() -> str:
    return json.dumps(app.openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def test_openapi_matches_snapshot() -> None:
    current = _render()
    if os.getenv("UPDATE_SNAPSHOTS") == "1":
        SNAPSHOT.write_text(current, encoding="utf-8")
    assert SNAPSHOT.exists(), "run with UPDATE_SNAPSHOTS=1 to create the snapshot"
    assert current == SNAPSHOT.read_text(encoding="utf-8"), (
        "API contract changed. If intended, regenerate with UPDATE_SNAPSHOTS=1."
    )
