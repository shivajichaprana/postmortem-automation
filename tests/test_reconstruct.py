"""Evidence ordering, identity, window and CLI regression tests."""

import copy
import json
import subprocess
import sys

import pytest

from timeline.reconstruct import reconstruct

START = "2026-01-02T10:00:00Z"
END = "2026-01-02T11:00:00Z"


def alarm(identifier="a", at=START):
    return {
        "id": identifier,
        "occurred_at": at,
        "service": "example-api",
        "alarm": "latency",
        "state": "ALARM",
    }


def deploy(identifier="d", at=START):
    return {
        "id": identifier,
        "occurred_at": at,
        "service": "example-api",
        "revision": "example-release",
        "status": "succeeded",
    }


def test_merge_normalizes_offsets_and_retains_simultaneous_sources():
    report = reconstruct(
        [alarm("shared", "2026-01-02T15:30:00+05:30")],
        [deploy("shared")],
        START,
        END,
    )
    assert [(e["source"], e["source_id"]) for e in report["events"]] == [
        ("alarm", "shared"),
        ("deploy", "shared"),
    ]
    assert all(e["occurred_at"] == "2026-01-02T10:00:00+00:00" for e in report["events"])
    assert all(e["seconds_since_start"] == 0 for e in report["events"])


def test_exact_replays_are_counted_without_duplicating_the_timeline():
    original = alarm()
    report = reconstruct([original, copy.deepcopy(original)], [], START, END)
    assert report["input_count"] == 2
    assert report["duplicates_removed"] == 1
    assert len(report["events"]) == 1


def test_conflicting_replays_are_rejected_even_outside_the_window():
    with pytest.raises(ValueError, match="Conflicting"):
        reconstruct(
            [alarm(at="2026-01-01T00:00:00Z"), {**alarm(at="2026-01-01T00:00:00Z"), "state": "OK"}],
            [],
            START,
            END,
        )


def test_start_is_inclusive_and_end_exclusive():
    report = reconstruct(
        [
            alarm("before", "2026-01-02T09:59:59Z"),
            alarm("start"),
            alarm("inside", "2026-01-02T10:00:00.000001Z"),
            alarm("end", END),
        ],
        [],
        START,
        END,
    )
    assert [e["source_id"] for e in report["events"]] == ["start", "inside"]
    assert report["events"][1]["seconds_since_start"] == 0.000001
    assert report["outside_window_count"] == 2


def test_order_is_deterministic_and_inputs_are_preserved():
    rows = [alarm("z"), alarm("a")]
    original = copy.deepcopy(rows)
    assert reconstruct(rows, [], START, END) == reconstruct(list(reversed(rows)), [], START, END)
    assert rows == original


@pytest.mark.parametrize(
    "rows",
    [
        {},
        [None],
        [{**alarm(), "extra": True}],
        [{**alarm(), "id": ""}],
        [{**alarm(), "state": "unknown"}],
        [{**alarm(), "service": "x\ny"}],
    ],
)
def test_invalid_alarm_evidence_fails_as_a_whole(rows):
    with pytest.raises(ValueError):
        reconstruct(rows, [], START, END)


def test_invalid_deploy_status_is_rejected():
    with pytest.raises(ValueError):
        reconstruct([], [{**deploy(), "status": "unknown"}], START, END)


@pytest.mark.parametrize("start,end", [(START, START), (END, START), ("bad", END)])
def test_invalid_windows_are_rejected(start, end):
    with pytest.raises(ValueError):
        reconstruct([], [], start, end)


def test_empty_exports_produce_an_explicit_empty_timeline():
    result = reconstruct([], [], START, END)
    assert result["events"] == []
    assert (
        result["input_count"] == result["duplicates_removed"] == result["outside_window_count"] == 0
    )


def test_cli_outputs_json_and_reports_errors_without_partial_results(tmp_path):
    alarms = tmp_path / "alarms.json"
    deploys = tmp_path / "deploys.json"
    alarms.write_text(json.dumps([alarm()]))
    deploys.write_text("[]")
    command = [
        sys.executable,
        "-m",
        "timeline.reconstruct",
        "--alarms",
        str(alarms),
        "--deploys",
        str(deploys),
        "--from",
        START,
        "--to",
        END,
    ]
    result = subprocess.run(command, check=True, capture_output=True, text=True)
    assert json.loads(result.stdout) == reconstruct([alarm()], [], START, END)
    alarms.write_text("{broken")
    failed = subprocess.run(command, check=False, capture_output=True, text=True)
    assert failed.returncode == 2 and failed.stdout == ""
    assert "Cannot reconstruct timeline" in failed.stderr
