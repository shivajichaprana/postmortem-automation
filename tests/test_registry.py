"""Provider-free Terraform plans must produce snapshots accepted by the tracker."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from actions.track import track

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def registry(tmp_path_factory):
    directory = tmp_path_factory.mktemp("registry")
    shutil.copyfile(ROOT / "actions.tf", directory / "actions.tf")
    subprocess.run(
        ["terraform", "init", "-backend=false", "-input=false", "-no-color"],
        cwd=directory,
        check=True,
        capture_output=True,
        text=True,
    )
    return directory


def plan(registry, rows):
    (registry / "inputs.tfvars.json").write_text(json.dumps({"actions": rows}))
    return subprocess.run(
        [
            "terraform",
            "plan",
            "-input=false",
            "-no-color",
            "-lock=false",
            "-refresh=false",
            "-var-file=inputs.tfvars.json",
            "-out=registry.tfplan",
        ],
        cwd=registry,
        check=False,
        capture_output=True,
        text=True,
    )


def row():
    example = json.loads((ROOT / "examples/actions.json").read_text())[0]
    return {key: value for key, value in example.items() if key != "id"}


def test_plan_exports_ordered_snapshot_with_explicit_nulls_and_no_resources(registry):
    completed = {
        **row(),
        "status": "done",
        "completed_at": "2026-01-03T10:00:00Z",
        "updated_at": "2026-01-03T10:00:00Z",
        "verification": "Recorded exercise",
    }
    result = plan(registry, {"z-example": row(), "a-example": completed})
    assert result.returncode == 0, result.stderr
    shown = subprocess.run(
        ["terraform", "show", "-json", "registry.tfplan"],
        cwd=registry,
        capture_output=True,
        text=True,
        check=True,
    )
    document = json.loads(shown.stdout)
    assert not document.get("resource_changes")
    snapshot = document["planned_values"]["outputs"]["action_snapshot"]["value"]
    assert [action["id"] for action in snapshot] == ["a-example", "z-example"]
    assert snapshot[1]["completed_at"] is None
    report = track(snapshot, "2026-01-06T12:00:00Z")
    assert report["status_counts"]["done"] == 1
    assert report["overdue_count"] == 1


@pytest.mark.parametrize(
    "updates",
    [
        {"status": "unknown"},
        {"status": "done", "completed_at": None},
        {"status": "in_progress", "owner": None},
        {"title": ""},
        {"created_at": "bad"},
        {"owner": "  "},
        {"completed_at": "2026-01-03T10:00:00Z"},
        {"due_at": "bad"},
    ],
)
def test_registry_rejects_invalid_action_contract(registry, updates):
    result = plan(registry, {"action-example": {**row(), **updates}})
    assert result.returncode != 0
    assert "Invalid value for variable" in result.stderr
