"""Temporal candidate boundaries, source identity and CLI regression tests."""

import copy
import json
import math
import subprocess
import sys

import pytest

from correlate.changes import correlate
from correlate.window import around

AT = "2026-01-02T10:00:00Z"


def change(identifier="change-a", at=AT, service="example-api"):
    return {"id": identifier, "occurred_at": at, "service": service, "reference": "example-change"}


def deployment(identifier="change-a", at=AT):
    return {
        "id": identifier,
        "occurred_at": at,
        "service": "example-api",
        "revision": "example-release",
        "status": "succeeded",
    }


def test_window_boundaries_are_inclusive_and_offsets_are_signed():
    result = correlate(
        [deployment(at="2026-01-02T09:00:00Z")],
        [change(at="2026-01-02T15:30:00+05:30")],
        [change(at="2026-01-02T10:15:00Z")],
        "example-api",
        AT,
    )
    assert [c["kind"] for c in result["candidates"]] == ["deploy", "flag", "configuration"]
    assert [c["seconds_from_incident"] for c in result["candidates"]] == [-3600, 0, 900]
    assert [c["relation"] for c in result["candidates"]] == ["before", "simultaneous", "after"]


def test_other_services_and_outside_changes_are_counted():
    result = correlate(
        [],
        [
            change("a", service="another-api"),
            change("b", at="2026-01-02T10:15:00.000001Z"),
            change("c"),
        ],
        [],
        "example-api",
        AT,
    )
    assert [c["source_id"] for c in result["candidates"]] == ["c"]
    assert result["other_service_count"] == 1
    assert result["outside_window_count"] == 1
    assert result["input_count"] == 3


def test_replays_collapse_while_conflicts_fail():
    data = change()
    result = correlate([], [data, copy.deepcopy(data)], [], "example-api", AT)
    assert result["duplicates_removed"] == 1 and len(result["candidates"]) == 1
    with pytest.raises(ValueError, match="Conflicting"):
        correlate([], [data, {**data, "reference": "different"}], [], "example-api", AT)


def test_zero_window_and_empty_evidence():
    result = correlate(
        [], [change(), change("later", "2026-01-02T10:00:00.000001Z")], [], "example-api", AT, 0, 0
    )
    assert len(result["candidates"]) == 1
    assert correlate([], [], [], "example-api", AT)["candidates"] == []


@pytest.mark.parametrize("duration", [-1, math.inf, math.nan, True])
def test_invalid_window_durations_are_rejected(duration):
    with pytest.raises(ValueError):
        around(AT, duration, 0)
    with pytest.raises(ValueError):
        around(AT, 0, duration)


def test_window_overflow_is_reported_as_invalid_input():
    with pytest.raises(ValueError, match="supported dates"):
        around("0001-01-01T00:00:00Z", 1, 0)


@pytest.mark.parametrize("rows", [{}, [None], [{"id": "x"}], [{**change(), "reference": ""}]])
def test_invalid_change_evidence_is_rejected(rows):
    with pytest.raises(ValueError):
        correlate([], rows, [], "example-api", AT)


def test_input_permutation_preserves_results_and_input_data():
    rows = [change("z"), change("a")]
    original = copy.deepcopy(rows)
    assert correlate([], rows, [], "example-api", AT) == correlate(
        [], list(reversed(rows)), [], "example-api", AT
    )
    assert rows == original


def test_cli_success_and_invalid_duration_produce_distinct_exit_codes(tmp_path):
    paths = [tmp_path / name for name in ["deploys.json", "flags.json", "config.json"]]
    for path, data in zip(paths, [[], [change()], []], strict=True):
        path.write_text(json.dumps(data))
    command = [
        sys.executable,
        "-m",
        "correlate.changes",
        "--deploys",
        str(paths[0]),
        "--flags",
        str(paths[1]),
        "--configuration",
        str(paths[2]),
        "--service",
        "example-api",
        "--incident-at",
        AT,
    ]
    good = subprocess.run(command, check=True, capture_output=True, text=True)
    assert json.loads(good.stdout)["candidates"][0]["kind"] == "flag"
    bad = subprocess.run(
        [*command, "--before-minutes", "nan"], check=False, capture_output=True, text=True
    )
    assert bad.returncode == 2 and bad.stdout == ""
    assert "Cannot correlate changes" in bad.stderr
