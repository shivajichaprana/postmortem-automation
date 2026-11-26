"""Source-boundary tests for unambiguous evidence timestamps and JSON."""

from datetime import datetime, timezone

import pytest

from timeline.sources import load_json, parse_timestamp


def test_equivalent_offsets_identify_the_same_instant():
    assert parse_timestamp("2026-01-02T10:30:00+05:30") == datetime(
        2026, 1, 2, 5, 0, tzinfo=timezone.utc
    )
    assert parse_timestamp("2026-01-02T05:00:00Z") == parse_timestamp("2026-01-02T10:30:00+05:30")


@pytest.mark.parametrize(
    "value",
    [
        "2026-01-02T05:00:00-00:00",
        "2026-01-02T05:00:00+01:99",
        "2026-01-02T05:00:00",
        "2026-02-30T00:00:00Z",
        "2026-01-02",
        None,
        42,
        "0001-01-01T00:00:00+01:00",
    ],
)
def test_ambiguous_invalid_or_out_of_range_timestamps_are_rejected(value):
    with pytest.raises(ValueError):
        parse_timestamp(value)


def test_duplicate_fields_do_not_silently_overwrite_evidence(tmp_path):
    source = tmp_path / "records.json"
    source.write_text('[{"id":"first","id":"second"}]')
    with pytest.raises(ValueError, match="Duplicate"):
        load_json(source)
