"""Render a blameless Markdown draft from local incident metadata and evidence."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from string import Template
from typing import cast

from correlate.changes import correlate
from timeline.reconstruct import reconstruct
from timeline.sources import load_json, parse_timestamp, required_text

TEMPLATE = Path(__file__).parent / "templates" / "postmortem.md"


def markdown(value: object) -> str:
    """Escape data used in headings and table cells, including raw HTML."""
    return re.sub(r"([\\`*_{}\[\]()#+.!|>~-])", r"\\\1", html.escape(str(value), quote=True))


def table(rows: list[list[object]], headers: list[str]) -> str:
    if not rows:
        return "No matching evidence in the supplied exports."
    return "\n".join(
        [
            "| " + " | ".join(headers) + " |",
            "| " + " | ".join("---" for _ in headers) + " |",
            *("| " + " | ".join(markdown(cell) for cell in row) + " |" for row in rows),
        ]
    )


def draft(
    incident: object,
    alarms: object,
    deploys: object,
    flags: object,
    configuration: object,
    before_minutes: float = 60,
    after_minutes: float = 15,
) -> str:
    if not isinstance(incident, dict) or incident.keys() != {
        "id",
        "title",
        "service",
        "impact",
        "incident_at",
        "window_start",
        "window_end",
    }:
        raise ValueError("Incident metadata has missing or unexpected fields.")
    data = cast(dict[str, object], incident)
    identifier, title, service = (required_text(data[key]) for key in ("id", "title", "service"))
    anchor = parse_timestamp(data["incident_at"])
    start, end = parse_timestamp(data["window_start"]), parse_timestamp(data["window_end"])
    if not start <= anchor < end:
        raise ValueError("Incident anchor must be inside the evidence window.")
    impact = (
        "Awaiting a confirmed impact assessment."
        if data["impact"] is None
        else required_text(data["impact"])
    )
    timeline = reconstruct(alarms, deploys, start.isoformat(), end.isoformat())
    changes = correlate(
        deploys, flags, configuration, service, anchor.isoformat(), before_minutes, after_minutes
    )
    events = cast(list[dict[str, object]], timeline["events"])
    candidates = cast(list[dict[str, object]], changes["candidates"])
    change_window = cast(dict[str, str], changes["window"])
    timeline_rows = [
        [
            event["occurred_at"],
            event["source"],
            event["source_id"],
            event["service"],
            json.dumps(event["details"], sort_keys=True),
        ]
        for event in events
    ]
    change_rows = [
        [
            candidate["occurred_at"],
            candidate["kind"],
            candidate["source_id"],
            candidate["seconds_from_incident"],
            json.dumps(candidate["details"], sort_keys=True),
        ]
        for candidate in candidates
    ]
    return Template(TEMPLATE.read_text(encoding="utf-8")).substitute(
        title=markdown(title),
        incident_id=markdown(identifier),
        service=markdown(service),
        incident_at=markdown(anchor.isoformat()),
        evidence_window=markdown(f"{start.isoformat()} to {end.isoformat()}"),
        impact=markdown(impact),
        timeline=table(timeline_rows, ["Time (UTC)", "Source", "ID", "Service", "Details"]),
        timeline_counts=markdown(
            f"input {timeline['input_count']}, "
            f"duplicates removed {timeline['duplicates_removed']}, "
            f"outside window {timeline['outside_window_count']}"
        ),
        changes=table(change_rows, ["Time (UTC)", "Kind", "ID", "Offset seconds", "Details"]),
        change_window=markdown(
            f"{change_window['start_inclusive']} to {change_window['end_inclusive']}"
        ),
        change_counts=markdown(
            f"input {changes['input_count']}, duplicates removed {changes['duplicates_removed']}, "
            f"other services {changes['other_service_count']}, "
            f"outside window {changes['outside_window_count']}"
        ),
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("incident", "alarms", "deploys", "flags", "configuration"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--before-minutes", type=float, default=60)
    parser.add_argument("--after-minutes", type=float, default=15)
    args = parser.parse_args(argv)
    try:
        result = draft(
            load_json(args.incident),
            load_json(args.alarms),
            load_json(args.deploys),
            load_json(args.flags),
            load_json(args.configuration),
            args.before_minutes,
            args.after_minutes,
        )
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Cannot draft postmortem: {exc}", file=sys.stderr)
        return 2
    print(result, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
