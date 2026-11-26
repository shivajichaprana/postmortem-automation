"""Strict local JSON and timestamp handling for incident evidence."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)


def parse_timestamp(value: object) -> datetime:
    """Return an aware UTC instant. Require an explicit RFC3339-style offset."""
    if not isinstance(value, str) or not TIMESTAMP.fullmatch(value) or value.endswith("-00:00"):
        raise ValueError("Timestamps require seconds and an explicit UTC offset.")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except (ValueError, OverflowError) as exc:
        raise ValueError("Timestamp is invalid or outside the supported UTC range.") from exc


def unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON object field.")
        result[key] = value
    return result


def load_json(path: Path) -> object:
    """Read evidence without accepting overwritten duplicate fields."""
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
