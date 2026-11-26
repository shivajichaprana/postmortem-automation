"""Strict local JSON and timestamp handling for incident evidence."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, cast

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


Source = Literal["alarm", "deploy"]


@dataclass(frozen=True)
class Event:
    source: Source
    source_id: str
    occurred_at: datetime
    service: str
    details: dict[str, str]


def required_text(value: object) -> str:
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise ValueError("Event fields must contain nonempty printable strings.")
    return value.strip()


def parse_events(source: object, kind: Source) -> list[Event]:
    """Parse a normalized export. Vendor API envelopes must be adapted upstream."""
    if not isinstance(source, list):
        raise ValueError(f"{kind} evidence must be a JSON array.")
    detail_fields = {"alarm": {"alarm", "state"}, "deploy": {"revision", "status"}}[kind]
    expected = {"id", "occurred_at", "service"} | detail_fields
    events = []
    for index, value in enumerate(source, start=1):
        if not isinstance(value, dict) or value.keys() != expected:
            raise ValueError(f"{kind} row {index} has missing or unexpected fields.")
        record = cast(dict[str, object], value)
        details = {key: required_text(record[key]) for key in sorted(detail_fields)}
        if kind == "alarm" and details["state"] not in {"ALARM", "OK", "INSUFFICIENT_DATA"}:
            raise ValueError(f"alarm row {index} has an unsupported state.")
        if kind == "deploy" and details["status"] not in {
            "started",
            "succeeded",
            "failed",
            "rolled_back",
        }:
            raise ValueError(f"deploy row {index} has an unsupported status.")
        events.append(
            Event(
                source=kind,
                source_id=required_text(record["id"]),
                occurred_at=parse_timestamp(record["occurred_at"]),
                service=required_text(record["service"]),
                details=details,
            )
        )
    return events
