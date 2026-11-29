"""Find earlier incidents sharing a reviewed service and pattern signature."""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import cast

from timeline.sources import load_json, parse_timestamp, required_text


@dataclass(frozen=True)
class Incident:
    id: str
    service: str
    signature: str
    occurred_at: datetime


def parse_incident(value: object) -> Incident:
    if not isinstance(value, dict) or value.keys() != {"id", "service", "signature", "occurred_at"}:
        raise ValueError("Recurrence incident has missing or unexpected fields.")
    row = cast(dict[str, object], value)
    return Incident(
        required_text(row["id"]),
        required_text(row["service"]),
        required_text(row["signature"]),
        parse_timestamp(row["occurred_at"]),
    )


def match(incident: object, history: object, lookback_days: float = 90) -> dict[str, object]:
    """Exact signature matching is an investigation aid, not a causal inference."""
    current = parse_incident(incident)
    if isinstance(lookback_days, bool) or not isinstance(lookback_days, (int, float)):
        raise ValueError("Lookback must be a finite nonnegative number of days.")
    try:
        if not math.isfinite(lookback_days) or lookback_days < 0:
            raise ValueError("Lookback must be a finite nonnegative number of days.")
        start = current.occurred_at - timedelta(days=lookback_days)
    except OverflowError as exc:
        raise ValueError("Lookback exceeds the supported timestamp range.") from exc
    if not isinstance(history, list):
        raise ValueError("Incident history must be a JSON array.")
    unique: dict[str, Incident] = {}
    for value in history:
        prior = parse_incident(value)
        if prior.id in unique and unique[prior.id] != prior:
            raise ValueError("Conflicting incidents share an ID.")
        if prior.id == current.id and prior != current:
            raise ValueError("History conflicts with the current incident ID.")
        unique[prior.id] = prior
    matches = []
    excluded = dict.fromkeys(["current", "other_service", "other_signature", "outside_window"], 0)
    for prior in sorted(unique.values(), key=lambda item: (item.occurred_at, item.id)):
        if prior.id == current.id:
            excluded["current"] += 1
        elif prior.service != current.service:
            excluded["other_service"] += 1
        elif prior.signature != current.signature:
            excluded["other_signature"] += 1
        elif not start <= prior.occurred_at < current.occurred_at:
            excluded["outside_window"] += 1
        else:
            matches.append(
                {
                    "id": prior.id,
                    "occurred_at": prior.occurred_at.isoformat(),
                    "age_seconds": (current.occurred_at - prior.occurred_at).total_seconds(),
                }
            )
    return {
        "incident_id": current.id,
        "service": current.service,
        "signature": current.signature,
        "window": {
            "start_inclusive": start.isoformat(),
            "end_exclusive": current.occurred_at.isoformat(),
        },
        "input_count": len(history),
        "duplicates_removed": len(history) - len(unique),
        "excluded_counts": excluded,
        "match_count": len(matches),
        "repeated_pattern": bool(matches),
        "matches": matches,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--incident", required=True, type=Path)
    parser.add_argument("--history", required=True, type=Path)
    parser.add_argument("--lookback-days", type=float, default=90)
    args = parser.parse_args()
    try:
        result = match(load_json(args.incident), load_json(args.history), args.lookback_days)
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Cannot match recurrence: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
