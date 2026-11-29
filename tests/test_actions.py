"""Action snapshot integrity, backlog boundaries, and local CLI contracts."""

import copy
import json
import subprocess
import sys

import pytest

from actions.track import track

AS_OF = "2026-01-05T12:00:00Z"


def action(**updates):
    return {
        "id": "action-example",
        "incident_id": "incident-example",
        "service": "example-api",
        "title": "Exercise recovery",
        "owner": "example-team",
        "status": "open",
        "due_at": AS_OF,
        "created_at": "2026-01-02T12:00:00Z",
        "updated_at": "2026-01-03T12:00:00Z",
        "completed_at": None,
        "verification": None,
        **updates,
    }


def test_backlog_boundaries_and_status_accounting():
    rows = [
        action(id="a", due_at="2026-01-05T11:59:59Z"),
        action(id="b"),
        action(id="c", owner=None, due_at=None),
        action(
            id="d",
            status="done",
            completed_at="2026-01-03T10:00:00Z",
            verification="Synthetic recovery duration recorded",
            due_at="2026-01-04T12:00:00Z",
        ),
        action(id="e", status="cancelled", owner=None, due_at=None),
        action(id="f", status="in_progress"),
    ]
    result = track(rows, AS_OF)
    assert result["overdue_count"] == 1
    assert result["unassigned_active_count"] == 1
    assert result["unscheduled_active_count"] == 1
    assert result["status_counts"] == {"open": 3, "in_progress": 1, "done": 1, "cancelled": 1}
    assert [row["overdue"] for row in result["actions"]] == [
        True,
        False,
        False,
        False,
        False,
        False,
    ]


def test_normalized_replays_count_once_without_mutation():
    original = action()
    before = copy.deepcopy(original)
    replay = action(due_at="2026-01-05T17:30:00+05:30", owner=" example-team ")
    result = track([original, replay], AS_OF)
    assert result["input_count"] == 2 and result["duplicates_removed"] == 1
    assert result["actions"][0]["due_at"] == "2026-01-05T12:00:00+00:00"
    assert original == before


def test_order_and_utc_report_time_are_deterministic():
    rows = [action(id="z"), action(id="a")]
    assert track(rows, AS_OF) == track(rows[::-1], "2026-01-05T17:30:00+05:30")
    assert [row["id"] for row in track(rows, AS_OF)["actions"]] == ["a", "z"]


def test_conflicting_snapshot_is_not_an_implicit_update():
    with pytest.raises(ValueError, match="Conflicting"):
        track([action(), action(status="in_progress")], AS_OF)


@pytest.mark.parametrize(
    "updates",
    [
        {"status": "unknown"},
        {"title": ""},
        {"owner": "bad\nowner"},
        {"status": "in_progress", "owner": None},
        {"status": "done"},
        {"status": "done", "completed_at": "2026-01-03T10:00:00Z", "verification": ""},
        {"status": "done", "completed_at": "2026-01-01T10:00:00Z", "verification": "record"},
        {"status": "done", "completed_at": "2026-01-04T10:00:00Z", "verification": "record"},
        {"completed_at": "2026-01-03T10:00:00Z"},
        {"updated_at": "2026-01-01T12:00:00Z"},
        {"updated_at": "2026-01-06T12:00:00Z"},
        {"due_at": "2026-01-01T12:00:00Z"},
        {"due_at": "2026-01-05"},
        {"verification": False},
        {"extra": "field"},
    ],
)
def test_invalid_and_future_snapshots_fail(updates):
    with pytest.raises(ValueError):
        track([action(**updates)], AS_OF)


@pytest.mark.parametrize("source", [None, {}, "bad", [None]])
def test_registry_requires_array_of_objects(source):
    with pytest.raises(ValueError):
        track(source, AS_OF)


def test_empty_snapshot_and_invalid_reporting_instant():
    result = track([], AS_OF)
    assert result["actions"] == [] and result["overdue_count"] == 0
    with pytest.raises(ValueError):
        track([], "2026-01-05T12:00:00")


def test_cli_prints_json_or_only_an_error(tmp_path):
    path = tmp_path / "actions.json"
    path.write_text(json.dumps([action()]))
    command = [sys.executable, "-m", "actions.track", "--actions", str(path), "--as-of", AS_OF]
    good = subprocess.run(command, capture_output=True, text=True, check=True)
    assert json.loads(good.stdout)["status_counts"]["open"] == 1
    path.write_text('[{"id":"one","id":"two"}]')
    bad = subprocess.run(command, capture_output=True, text=True, check=False)
    assert bad.returncode == 2 and bad.stdout == ""
    assert "Cannot track actions" in bad.stderr
