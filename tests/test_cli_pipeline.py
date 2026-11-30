"""Exercise documented commands as a deterministic local evidence-to-review pipeline."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ["alarms", "deploys", "flags", "configuration"]


def run(module, *arguments, seed="17"):
    return subprocess.run(
        [sys.executable, "-m", module, *arguments],
        cwd=ROOT,
        env={**os.environ, "PYTHONHASHSEED": seed},
        check=False,
        capture_output=True,
        text=True,
    )


def example_arguments(*sources):
    return [
        argument
        for source in sources
        for argument in ["--" + source, str(ROOT / "examples" / f"{source}.json")]
    ]


def test_documented_exports_reconstruct_correlate_and_draft_consistently():
    timeline = run(
        "timeline.reconstruct",
        *example_arguments("alarms", "deploys"),
        "--from",
        "2026-01-02T10:00:00Z",
        "--to",
        "2026-01-02T11:00:00Z",
    )
    assert timeline.returncode == 0, timeline.stderr
    events = json.loads(timeline.stdout)
    assert len(events["events"]) == events["input_count"] == 4
    correlation = run(
        "correlate.changes",
        *example_arguments("deploys", "flags", "configuration"),
        "--service",
        "example-api",
        "--incident-at",
        "2026-01-02T10:10:00Z",
    )
    assert correlation.returncode == 0, correlation.stderr
    changes = json.loads(correlation.stdout)
    assert {row["kind"] for row in changes["candidates"]} == {"deploy", "flag", "configuration"}
    draft_args = example_arguments("incident", *SOURCES)
    document = run("report.draft", *draft_args)
    assert document.returncode == 0, document.stderr
    assert document.stdout.startswith("# Postmortem draft")
    for event in events["events"]:
        escaped_id = event["source_id"].replace("-", "\\-")
        assert escaped_id in document.stdout
    assert "Awaiting a confirmed impact assessment" in document.stdout
    assert "Temporal proximity alone cannot establish a cause" in document.stdout
    assert run("report.draft", *draft_args, seed="93").stdout == document.stdout


def test_documented_action_and_recurrence_commands_produce_reviewable_results():
    tracking_args = example_arguments("actions") + ["--as-of", "2026-01-06T12:00:00Z"]
    tracking = run("actions.track", *tracking_args)
    assert tracking.returncode == 0, tracking.stderr
    backlog = json.loads(tracking.stdout)
    assert backlog["overdue_count"] == 1
    assert backlog["actions"][0]["status"] == "open"
    recurrence_args = [
        "--incident",
        str(ROOT / "examples/recurrence-incident.json"),
        "--history",
        str(ROOT / "examples/incident-history.json"),
    ]
    recurrence = run("actions.recurrence", *recurrence_args)
    assert recurrence.returncode == 0, recurrence.stderr
    history = json.loads(recurrence.stdout)
    assert history["repeated_pattern"] is True
    assert history["matches"][0]["id"] == "incident-earlier"
    assert run("actions.track", *tracking_args, seed="93").stdout == tracking.stdout
    assert run("actions.recurrence", *recurrence_args, seed="93").stdout == recurrence.stdout


@pytest.mark.parametrize(
    "module,arguments",
    [
        (
            "timeline.reconstruct",
            example_arguments("alarms", "deploys")
            + ["--from", "2026-01-02T10:00:00Z", "--to", "2026-01-02T10:00:00Z"],
        ),
        (
            "correlate.changes",
            example_arguments("deploys", "flags", "configuration")
            + [
                "--service",
                "example-api",
                "--incident-at",
                "2026-01-02T10:10:00Z",
                "--after-minutes",
                "inf",
            ],
        ),
        ("actions.track", example_arguments("actions") + ["--as-of", "2026-01-01T00:00:00Z"]),
        (
            "actions.recurrence",
            [
                "--incident",
                str(ROOT / "examples/recurrence-incident.json"),
                "--history",
                str(ROOT / "examples/incident-history.json"),
                "--lookback-days",
                "-1",
            ],
        ),
    ],
)
def test_failed_pipeline_stage_never_emits_a_partial_report(module, arguments):
    result = run(module, *arguments)
    assert result.returncode == 2
    assert result.stdout == "" and "Cannot " in result.stderr


def test_draft_rejects_conflicting_evidence_before_emitting_a_document(tmp_path):
    records = json.loads((ROOT / "examples/alarms.json").read_text())
    records.append({**records[0], "state": "OK"})
    path = tmp_path / "conflicting.json"
    path.write_text(json.dumps(records))
    result = run(
        "report.draft",
        *example_arguments("incident", "deploys", "flags", "configuration"),
        "--alarms",
        str(path),
    )
    assert result.returncode == 2 and result.stdout == ""
    assert "Conflicting" in result.stderr
