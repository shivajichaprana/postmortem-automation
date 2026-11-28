"""Evidence preservation and review boundaries for generated documents."""

import copy
import json
import subprocess
import sys

import pytest

from report.draft import draft


def incident():
    return {
        "id": "incident-example",
        "title": "Example incident",
        "service": "example-api",
        "impact": None,
        "incident_at": "2026-01-02T10:10:00Z",
        "window_start": "2026-01-02T10:00:00Z",
        "window_end": "2026-01-02T11:00:00Z",
    }


def alarm():
    return {
        "id": "alarm-a",
        "occurred_at": "2026-01-02T10:10:00Z",
        "service": "example-api",
        "alarm": "latency",
        "state": "ALARM",
    }


def test_draft_retains_source_identity_and_marks_unverified_sections():
    result = draft(incident(), [alarm()], [], [], [])
    assert "alarm\\-a" in result
    assert "ALARM" in result
    assert "Awaiting a confirmed impact assessment" in result
    assert "To be established during review" in result
    assert "Unassigned" in result and "Unscheduled" in result
    assert "Draft for team review" in result
    assert "input 1, duplicates removed 0" in result


def test_provided_impact_is_preserved_as_data():
    data = incident()
    data["impact"] = "Requests failed for the example service."
    assert "Requests failed for the example service\\." in draft(data, [], [], [], [])


def test_markdown_and_html_in_evidence_cannot_add_structure():
    data = incident()
    data["title"] = "<script>alert(1)</script> | [link](https://example.invalid)"
    row = alarm()
    row["alarm"] = "a|b`c"
    result = draft(data, [row], [], [], [])
    assert "<script>" not in result
    assert "&lt;script&gt;" in result
    assert "\\| \\[link\\]\\(" in result
    assert "a\\|b\\`c" in result


def test_empty_evidence_keeps_sections_and_explicit_empty_message():
    result = draft(incident(), [], [], [], [])
    assert result.count("No matching evidence in the supplied exports.") == 2
    assert "## Evidence timeline" in result and "## Changes for investigation" in result


@pytest.mark.parametrize(
    "key,value",
    [
        ("title", ""),
        ("impact", 3),
        ("incident_at", "2026-01-02T11:00:00Z"),
        ("window_start", "bad"),
        ("service", "bad\nservice"),
    ],
)
def test_invalid_metadata_is_rejected(key, value):
    data = incident()
    data[key] = value
    with pytest.raises(ValueError):
        draft(data, [], [], [], [])


def test_duplicate_evidence_conflict_stops_drafting():
    with pytest.raises(ValueError, match="Conflicting"):
        draft(incident(), [alarm(), {**alarm(), "state": "OK"}], [], [], [])


def test_generation_is_deterministic_and_preserves_input():
    data = incident()
    original = copy.deepcopy(data)
    first = draft(data, [alarm()], [], [], [])
    assert first == draft(data, [alarm()], [], [], [])
    assert data == original


def test_cli_renders_template_and_fails_without_partial_document(tmp_path):
    sources = {
        "incident": incident(),
        "alarms": [alarm()],
        "deploys": [],
        "flags": [],
        "configuration": [],
    }
    command = [sys.executable, "-m", "report.draft"]
    for name, value in sources.items():
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(value))
        command.extend(["--" + name, str(path)])
    good = subprocess.run(command, check=True, capture_output=True, text=True)
    assert good.stdout.startswith("# Postmortem draft")
    (tmp_path / "incident.json").write_text("{bad")
    bad = subprocess.run(command, check=False, capture_output=True, text=True)
    assert bad.returncode == 2 and bad.stdout == ""
    assert "Cannot draft postmortem" in bad.stderr


def test_timeline_and_change_candidates_keep_their_separate_scope():
    deploys = [
        {
            "id": "deploy-before",
            "occurred_at": "2026-01-02T09:59:00Z",
            "service": "example-api",
            "revision": "example-revision",
            "status": "succeeded",
        }
    ]
    alarms = [{**alarm(), "service": "other-api"}]
    flag = {
        "id": "flag-at-anchor",
        "occurred_at": "2026-01-02T10:10:00Z",
        "service": "example-api",
        "reference": "example-audit",
    }
    result = draft(incident(), alarms, deploys, [flag, flag], [])
    timeline, changes = result.split("## Changes for investigation")
    assert "other\\-api" in timeline
    assert "deploy\\-before" not in timeline
    assert "outside window 1" in timeline
    assert "deploy\\-before" in changes and "flag\\-at\\-anchor" in changes
    assert "duplicates removed 1" in changes
    assert "Temporal proximity alone cannot establish a cause" in changes
