"""Find change candidates near an incident using local normalized evidence.

Usage: python -m correlate.changes --deploys deploys.json --flags flags.json
--configuration config.json --service example-api --incident-at <offset timestamp>
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal, cast

from correlate.window import around
from timeline.sources import load_json, parse_events, parse_timestamp, required_text

Kind = Literal["deploy", "flag", "configuration"]


@dataclass(frozen=True)
class Change:
    kind: Kind
    id: str
    occurred_at: datetime
    service: str
    details: dict[str, str]


def parse_changes(source: object, kind: Literal["flag", "configuration"]) -> list[Change]:
    if not isinstance(source, list):
        raise ValueError(f"{kind} changes must be a JSON array.")
    changes = []
    for index, value in enumerate(source, start=1):
        if not isinstance(value, dict) or value.keys() != {
            "id",
            "occurred_at",
            "service",
            "reference",
        }:
            raise ValueError(f"{kind} row {index} has missing or unexpected fields.")
        row = cast(dict[str, object], value)
        changes.append(
            Change(
                kind,
                required_text(row["id"]),
                parse_timestamp(row["occurred_at"]),
                required_text(row["service"]),
                {"reference": required_text(row["reference"])},
            )
        )
    return changes


def correlate(
    deploys: object,
    flags: object,
    configuration: object,
    service: str,
    incident_at: str,
    before_minutes: float = 60,
    after_minutes: float = 15,
) -> dict[str, object]:
    """List temporal candidates. Relative time alone cannot establish a cause."""
    service = required_text(service)
    window = around(incident_at, before_minutes, after_minutes)
    changes = [
        *(
            Change("deploy", event.source_id, event.occurred_at, event.service, event.details)
            for event in parse_events(deploys, "deploy")
        ),
        *parse_changes(flags, "flag"),
        *parse_changes(configuration, "configuration"),
    ]
    unique: dict[tuple[Kind, str], Change] = {}
    for change in changes:
        key = (change.kind, change.id)
        previous = unique.get(key)
        if previous is not None and previous != change:
            raise ValueError("Conflicting changes share a kind and ID.")
        unique[key] = change
    same_service = [change for change in unique.values() if change.service == service]
    selected = sorted(
        (change for change in same_service if window.start <= change.occurred_at <= window.end),
        key=lambda change: (change.occurred_at, change.kind, change.id),
    )
    return {
        "service": service,
        "incident_at": window.incident_at.isoformat(),
        "window": {
            "start_inclusive": window.start.isoformat(),
            "end_inclusive": window.end.isoformat(),
        },
        "input_count": len(changes),
        "duplicates_removed": len(changes) - len(unique),
        "other_service_count": len(unique) - len(same_service),
        "outside_window_count": len(same_service) - len(selected),
        "candidates": [
            {
                "kind": change.kind,
                "source_id": change.id,
                "occurred_at": change.occurred_at.isoformat(),
                "seconds_from_incident": (change.occurred_at - window.incident_at).total_seconds(),
                "relation": (
                    "before"
                    if change.occurred_at < window.incident_at
                    else "after"
                    if change.occurred_at > window.incident_at
                    else "simultaneous"
                ),
                "details": change.details,
            }
            for change in selected
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deploys", required=True, type=Path)
    parser.add_argument("--flags", required=True, type=Path)
    parser.add_argument("--configuration", required=True, type=Path)
    parser.add_argument("--service", required=True)
    parser.add_argument("--incident-at", required=True)
    parser.add_argument("--before-minutes", type=float, default=60)
    parser.add_argument("--after-minutes", type=float, default=15)
    args = parser.parse_args()
    try:
        report = correlate(
            load_json(args.deploys),
            load_json(args.flags),
            load_json(args.configuration),
            args.service,
            args.incident_at,
            args.before_minutes,
            args.after_minutes,
        )
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Cannot correlate changes: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
