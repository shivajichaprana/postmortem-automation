"""Recurrence investigation uses explicit signatures and distinct prior incidents."""

import copy
import json
import subprocess
import sys

import pytest

from actions.recurrence import match


def incident(**updates):
    return {
        "id": "current",
        "service": "example-api",
        "signature": "timeout-pattern",
        "occurred_at": "2026-01-02T10:00:00Z",
        **updates,
    }


def prior(**updates):
    return incident(**{"id": "prior", "occurred_at": "2026-01-01T10:00:00Z", **updates})


def test_exact_signature_service_and_inclusive_lookback_boundary():
    current = incident()
    history = [
        prior(),
        prior(id="lower", occurred_at="2025-12-31T10:00:00Z"),
        prior(id="old", occurred_at="2025-12-31T09:59:59Z"),
        prior(id="simultaneous", occurred_at=current["occurred_at"]),
        prior(id="future", occurred_at="2026-01-03T10:00:00Z"),
        prior(id="other-service", service="other-api"),
        prior(id="case-different", signature="Timeout-pattern"),
        current,
    ]
    result = match(current, history, 2)
    assert [row["id"] for row in result["matches"]] == ["lower", "prior"]
    assert [row["age_seconds"] for row in result["matches"]] == [172800, 86400]
    assert result["match_count"] == 2 and result["repeated_pattern"] is True
    assert result["excluded_counts"] == {
        "current": 1,
        "other_service": 1,
        "other_signature": 1,
        "outside_window": 3,
    }


def test_replays_and_offsets_do_not_inflate_recurrence():
    first = prior()
    replay = prior(occurred_at="2026-01-01T15:30:00+05:30", signature=" timeout-pattern ")
    result = match(incident(), [first, replay])
    assert result["duplicates_removed"] == 1 and result["match_count"] == 1


def test_deterministic_ties_and_no_input_mutation():
    history = [prior(id="z"), prior(id="a")]
    before = copy.deepcopy(history)
    assert match(incident(), history) == match(incident(), history[::-1])
    assert [row["id"] for row in match(incident(), history)["matches"]] == ["a", "z"]
    assert history == before


def test_zero_window_and_empty_history_do_not_imply_recurrence():
    assert match(incident(), [prior()], 0)["repeated_pattern"] is False
    assert match(incident(), [incident()])["match_count"] == 0
    assert match(incident(), [])["matches"] == []


def test_conflicts_rejected_even_outside_matching_scope():
    with pytest.raises(ValueError, match="Conflicting"):
        match(incident(), [prior(service="other-api"), prior(service="different-api")])
    with pytest.raises(ValueError, match="current incident"):
        match(incident(), [incident(signature="different")])


@pytest.mark.parametrize("days", [-1, True, float("nan"), float("inf"), 10**400, "one", 1e300])
def test_invalid_or_overflowing_window_is_rejected(days):
    with pytest.raises(ValueError):
        match(incident(), [], days)


@pytest.mark.parametrize(
    "value",
    [None, [], {}, incident(signature=""), incident(occurred_at="naive"), incident(extra="field")],
)
def test_invalid_incident_is_rejected(value):
    with pytest.raises(ValueError):
        match(value, [])


def test_bad_history_or_row_is_rejected():
    with pytest.raises(ValueError):
        match(incident(), {})
    with pytest.raises(ValueError):
        match(incident(), [None])


def test_cli_handles_evidence_and_validation_errors(tmp_path):
    query, history = tmp_path / "incident.json", tmp_path / "history.json"
    query.write_text(json.dumps(incident()))
    history.write_text(json.dumps([prior()]))
    command = [
        sys.executable,
        "-m",
        "actions.recurrence",
        "--incident",
        str(query),
        "--history",
        str(history),
    ]
    good = subprocess.run(command, capture_output=True, text=True, check=True)
    assert json.loads(good.stdout)["matches"][0]["id"] == "prior"
    history.write_text("{bad")
    bad = subprocess.run(command, capture_output=True, text=True, check=False)
    assert bad.returncode == 2 and bad.stdout == ""
    assert "Cannot match recurrence" in bad.stderr
