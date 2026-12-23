"""JSON exporter helper."""

from __future__ import annotations

import json
from typing import Any


def format_json(payload: dict[str, Any] | list[Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
