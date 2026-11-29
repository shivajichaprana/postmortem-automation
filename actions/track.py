"""Validate an action registry snapshot and report its backlog at an explicit instant."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import cast

from timeline.sources import load_json, parse_timestamp, required_text

ACTIVE = {"open", "in_progress"}
STATUSES = ACTIVE | {"done", "cancelled"}
FIELDS = {
    "id",
    "incident_id",
    "service",
    "title",
    "owner",
    "due_at",
    "status",
    "created_at",
    "updated_at",
    "completed_at",
    "verification",
}


@dataclass(frozen=True)
class Action:
    id: str
    incident_id: str
    service: str
    title: str
    owner: str | None
    due_at: datetime | None
    status: str
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None
    verification: str | None


def optional_text(value: object) -> str | None:
    return None if value is None else required_text(value)


def optional_time(value: object) -> datetime | None:
    return None if value is None else parse_timestamp(value)


def parse_action(value: object) -> Action:
    if not isinstance(value, dict) or value.keys() != FIELDS:
        raise ValueError("Action has missing or unexpected fields.")
    row = cast(dict[str, object], value)
    action = Action(
        required_text(row["id"]),
        required_text(row["incident_id"]),
        required_text(row["service"]),
        required_text(row["title"]),
        optional_text(row["owner"]),
        optional_time(row["due_at"]),
        required_text(row["status"]),
        parse_timestamp(row["created_at"]),
        parse_timestamp(row["updated_at"]),
        optional_time(row["completed_at"]),
        optional_text(row["verification"]),
    )
    if action.status not in STATUSES:
        raise ValueError("Action status must be open, in_progress, done, or cancelled.")
    if action.updated_at < action.created_at:
        raise ValueError("Action update precedes creation.")
    if action.due_at is not None and action.due_at < action.created_at:
        raise ValueError("Action due time precedes creation.")
    if action.status == "done":
        if action.owner is None or action.completed_at is None or action.verification is None:
            raise ValueError("Done actions require an owner, completion time, and verification.")
        if not action.created_at <= action.completed_at <= action.updated_at:
            raise ValueError("Action completion must fall between creation and update.")
    elif action.completed_at is not None:
        raise ValueError("Only done actions may have a completion time.")
    if action.status == "in_progress" and action.owner is None:
        raise ValueError("In-progress actions require an owner.")
    return action


def track(source: object, as_of: str) -> dict[str, object]:
    """Read a complete snapshot, collapse identical replays, and reject conflicting IDs."""
    instant = parse_timestamp(as_of)
    if not isinstance(source, list):
        raise ValueError("Actions must be a JSON array.")
    unique: dict[str, Action] = {}
    for value in source:
        action = parse_action(value)
        if action.updated_at > instant:
            raise ValueError("Snapshot contains an action updated after the reporting instant.")
        if action.id in unique and unique[action.id] != action:
            raise ValueError("Conflicting actions share an ID; supply one current snapshot per ID.")
        unique[action.id] = action
    rows = []
    overdue = unassigned = unscheduled = 0
    counts = dict.fromkeys(sorted(STATUSES), 0)
    for action in sorted(unique.values(), key=lambda item: item.id):
        active = action.status in ACTIVE
        late = active and action.due_at is not None and action.due_at < instant
        overdue += late
        unassigned += active and action.owner is None
        unscheduled += active and action.due_at is None
        counts[action.status] += 1
        row = {
            key: value.isoformat() if isinstance(value, datetime) else value
            for key, value in asdict(action).items()
        }
        row["overdue"] = late
        rows.append(row)
    return {
        "as_of": instant.isoformat(),
        "input_count": len(source),
        "duplicates_removed": len(source) - len(unique),
        "status_counts": counts,
        "overdue_count": overdue,
        "unassigned_active_count": unassigned,
        "unscheduled_active_count": unscheduled,
        "actions": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--actions", type=Path, required=True)
    parser.add_argument("--as-of", required=True)
    args = parser.parse_args()
    try:
        result = track(load_json(args.actions), args.as_of)
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Cannot track actions: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
