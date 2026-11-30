"""Cross-source identity, precision and accounting invariants for incident matching."""

import copy
from itertools import permutations

import pytest

from actions.recurrence import match
from correlate.changes import correlate
from correlate.window import around

ANCHOR = "2026-01-02T10:00:00Z"


def deployment(identifier, at=ANCHOR, service="example-api"):
    return {
        "id": identifier,
        "occurred_at": at,
        "service": service,
        "revision": "synthetic-revision",
        "status": "succeeded",
    }


def change(identifier, at=ANCHOR, service="example-api"):
    return {"id": identifier, "occurred_at": at, "service": service, "reference": "synthetic-audit"}


def incident(identifier, at=ANCHOR, service="example-api", signature="timeout"):
    return {"id": identifier, "occurred_at": at, "service": service, "signature": signature}


def test_same_id_has_three_independent_change_namespaces_and_stable_ties():
    result = correlate(
        [deployment("shared")], [change("shared")], [change("shared")], "example-api", ANCHOR
    )
    assert [(row["kind"], row["source_id"]) for row in result["candidates"]] == [
        ("configuration", "shared"),
        ("deploy", "shared"),
        ("flag", "shared"),
    ]
    assert result["duplicates_removed"] == 0
    assert result["candidates"][1]["details"] == {
        "revision": "synthetic-revision",
        "status": "succeeded",
    }


def test_all_source_permutations_preserve_candidates_and_account_for_every_record():
    deploys = [deployment("d"), deployment("d"), deployment("outside", "2026-01-01T00:00:00Z")]
    flags = [change("flag"), change("other", service="other-api")]
    configurations = [change("config"), change("config")]
    original = copy.deepcopy([deploys, flags, configurations])
    expected = correlate(deploys, flags, configurations, "example-api", ANCHOR)
    assert expected["input_count"] == 7
    assert expected["duplicates_removed"] == 2
    assert expected["other_service_count"] == expected["outside_window_count"] == 1
    assert len(expected["candidates"]) == 3
    assert expected["input_count"] == (
        expected["duplicates_removed"]
        + expected["other_service_count"]
        + expected["outside_window_count"]
        + len(expected["candidates"])
    )
    for ds in permutations(deploys):
        for fs in permutations(flags):
            for cs in permutations(configurations):
                assert correlate(list(ds), list(fs), list(cs), "example-api", ANCHOR) == expected
    assert [deploys, flags, configurations] == original


def test_normalized_id_service_and_offset_replays_collapse_per_kind():
    first = change("change")
    replay = {
        **first,
        "id": " change ",
        "service": " example-api ",
        "occurred_at": "2026-01-02T15:30:00+05:30",
        "reference": " synthetic-audit ",
    }
    result = correlate([], [first, replay], [first], " example-api ", ANCHOR, 0, 0)
    assert result["duplicates_removed"] == 1
    assert [row["kind"] for row in result["candidates"]] == ["configuration", "flag"]
    assert all(row["seconds_from_incident"] == 0 for row in result["candidates"])


@pytest.mark.parametrize("kind", ["deploy", "flag", "configuration"])
def test_conflicts_outside_both_service_and_window_still_fail(kind):
    source = deployment if kind == "deploy" else change
    first = source("conflict", "2020-01-01T00:00:00Z", "other-api")
    conflicting = {**first, "service": "different-api"}
    sources = {"deploy": [], "flag": [], "configuration": []}
    sources[kind] = [first, conflicting]
    with pytest.raises(ValueError, match="Conflicting"):
        correlate(
            sources["deploy"], sources["flag"], sources["configuration"], "example-api", ANCHOR
        )


def test_fractional_minutes_retain_microsecond_inclusive_boundaries():
    rows = [
        change("before", "2026-01-02T09:59:29.999999Z"),
        change("lower", "2026-01-02T09:59:30Z"),
        change("upper", "2026-01-02T10:00:15Z"),
        change("after", "2026-01-02T10:00:15.000001Z"),
    ]
    report = correlate([], rows, [], "example-api", ANCHOR, 0.5, 0.25)
    assert [row["source_id"] for row in report["candidates"]] == ["lower", "upper"]
    assert [row["seconds_from_incident"] for row in report["candidates"]] == [-30, 15]
    assert report["outside_window_count"] == 2


@pytest.mark.parametrize("side", ["before", "after"])
def test_huge_numeric_windows_are_invalid_input_instead_of_overflow(side):
    args = (10**400, 0) if side == "before" else (0, 10**400)
    with pytest.raises(ValueError):
        around(ANCHOR, *args)


def test_expanding_window_preserves_existing_candidates_without_changing_accounting():
    rows = [change("near"), change("far", "2026-01-02T08:00:00Z")]
    narrow = correlate([], rows, [], "example-api", ANCHOR)
    broad = correlate([], rows, [], "example-api", ANCHOR, 120, 15)
    assert narrow["candidates"][0] in broad["candidates"]
    assert broad["input_count"] == narrow["input_count"] == 2
    assert narrow["outside_window_count"] == 1 and broad["outside_window_count"] == 0


def test_fractional_day_lookback_is_a_utc_duration_across_calendar_boundaries():
    current = incident("current", "2026-01-02T00:30:00Z")
    history = [
        incident("lower", "2026-01-01T18:00:00-00:30"),
        incident("too-old", "2026-01-01T18:29:59.999999Z"),
        incident("last-prior", "2026-01-02T00:29:59.999999Z"),
        incident("same-time", current["occurred_at"]),
    ]
    result = match(current, history, 0.25)
    assert result["window"]["start_inclusive"] == "2026-01-01T18:30:00+00:00"
    assert [row["id"] for row in result["matches"]] == ["lower", "last-prior"]
    assert result["matches"][0]["age_seconds"] == 21600
    assert result["matches"][1]["age_seconds"] == 0.000001


def test_recurrence_exclusion_categories_partition_unique_history_in_priority_order():
    current = incident("current")
    previous = incident("prior", "2026-01-01T10:00:00Z")
    history = [
        current,
        current,
        previous,
        previous,
        incident("different-service", "2020-01-01T00:00:00Z", "other", "other"),
        incident("different-signature", "2020-01-01T00:00:00Z", signature="other"),
        incident("too-old", "2020-01-01T00:00:00Z"),
    ]
    result = match(current, history)
    assert result["input_count"] == 7 and result["duplicates_removed"] == 2
    assert result["excluded_counts"] == {
        "current": 1,
        "other_service": 1,
        "other_signature": 1,
        "outside_window": 1,
    }
    assert result["input_count"] == (
        result["duplicates_removed"]
        + sum(result["excluded_counts"].values())
        + result["match_count"]
    )


def test_recurrence_matches_are_invariant_under_all_input_orders():
    current = incident("current")
    prior = incident("prior", "2026-01-01T10:00:00Z")
    history = [
        prior,
        {**prior, "occurred_at": "2026-01-01T15:30:00+05:30"},
        incident("older", "2025-12-31T10:00:00Z"),
        current,
    ]
    expected = match(current, history)
    for rows in permutations(history):
        assert match(current, list(rows)) == expected


@pytest.mark.parametrize(
    "instant,days", [("0001-01-01T00:00:00Z", 1), ("9999-12-31T23:59:59Z", 1e20)]
)
def test_recurrence_date_overflow_is_a_validation_error(instant, days):
    with pytest.raises(ValueError, match="supported timestamp range"):
        match(incident("current", instant), [], days)
