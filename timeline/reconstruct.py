"""Reconstruct an incident timeline from local alarm and deployment JSON exports.

Run python -m timeline.reconstruct --alarms alarms.json --deploys deploys.json
--from <offset timestamp> --to <offset timestamp>. Output is deterministic JSON.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from timeline.sources import Event, Source, load_json, parse_events, parse_timestamp


def reconstruct(alarms: object, deploys: object, start: str, end: str) -> dict[str, object]:
    """Merge evidence in a start-inclusive, end-exclusive UTC window."""
    window_start, window_end = parse_timestamp(start), parse_timestamp(end)
    if window_start >= window_end:
        raise ValueError("Window end must be later than its start.")
    records = [*parse_events(alarms, "alarm"), *parse_events(deploys, "deploy")]
    unique: dict[tuple[Source, str], Event] = {}
    for event in records:
        key = (event.source, event.source_id)
        previous = unique.get(key)
        if previous is not None and previous != event:
            raise ValueError("Conflicting evidence shares a source and event ID.")
        unique[key] = event
    included = sorted(
        (e for e in unique.values() if window_start <= e.occurred_at < window_end),
        key=lambda e: (e.occurred_at, e.source, e.source_id),
    )
    return {
        "window": {"start": window_start.isoformat(), "end": window_end.isoformat()},
        "input_count": len(records),
        "duplicates_removed": len(records) - len(unique),
        "outside_window_count": len(unique) - len(included),
        "events": [
            {
                "source": event.source,
                "source_id": event.source_id,
                "occurred_at": event.occurred_at.isoformat(),
                "seconds_since_start": (event.occurred_at - window_start).total_seconds(),
                "service": event.service,
                "details": event.details,
            }
            for event in included
        ],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alarms", type=Path, required=True)
    parser.add_argument("--deploys", type=Path, required=True)
    parser.add_argument("--from", dest="start", required=True)
    parser.add_argument("--to", dest="end", required=True)
    args = parser.parse_args(argv)
    try:
        result = reconstruct(load_json(args.alarms), load_json(args.deploys), args.start, args.end)
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Cannot reconstruct timeline: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
