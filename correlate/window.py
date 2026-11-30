"""Explicit, bounded correlation windows around an incident timestamp."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite

from timeline.sources import parse_timestamp


@dataclass(frozen=True)
class Window:
    incident_at: datetime
    start: datetime
    end: datetime


def around(incident_at: str, before_minutes: float, after_minutes: float) -> Window:
    """Build an inclusive UTC window. Zero-width windows match the exact instant."""
    try:
        if any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not isfinite(value)
            or value < 0
            for value in (before_minutes, after_minutes)
        ):
            raise ValueError("Window durations must be finite, nonnegative minutes.")
        instant = parse_timestamp(incident_at)
        return Window(
            instant,
            instant - timedelta(minutes=before_minutes),
            instant + timedelta(minutes=after_minutes),
        )
    except OverflowError as exc:
        raise ValueError("Correlation window extends beyond the supported dates.") from exc
