# Postmortem automation

Local tools for reconstructing incident timelines from alarm and deployment
evidence. Use normalized JSON exports with stable source IDs and explicit
timestamp offsets. The runtime uses Python's standard library.

## Reconstruct a timeline

Run the included synthetic example from the repository root.

```sh
python3 -m timeline.reconstruct \
  --alarms examples/alarms.json --deploys examples/deploys.json \
  --from 2026-01-02T10:00:00Z --to 2026-01-02T11:00:00Z
```

The command prints a UTC timeline as JSON. The start is inclusive and the end
is exclusive. Every event retains its source, source ID, service and details,
along with elapsed seconds from the requested start. Simultaneous events use
source and ID as deterministic tie-breakers. Timing and ordering alone do not
establish causality.

## Evidence contract

Provide a JSON array in each file. Empty arrays are valid. Adapt vendor exports
to these fields before reconstruction.

| Source | Required fields | Supported state or status |
| --- | --- | --- |
| Alarm | `id`, `occurred_at`, `service`, `alarm`, `state` | `ALARM`, `OK`, `INSUFFICIENT_DATA` |
| Deployment | `id`, `occurred_at`, `service`, `revision`, `status` | `started`, `succeeded`, `failed`, `rolled_back` |

Use a distinct ID for each state transition or deployment event. A source and
ID identify one event across repeated exports. Identical replays are collapsed
and counted, while conflicting replays stop reconstruction. Alarm and deployment
IDs occupy separate namespaces. Conflicts are checked across the complete
inputs before the time window is applied.

Timestamps require seconds and an explicit offset, with up to six fractional
digits. Unknown offsets (`-00:00`) and naive timestamps are rejected.
The tool normalizes valid timestamps to UTC. Text fields must be nonempty and
printable. Missing or unexpected fields and duplicate JSON object keys are
rejected. A malformed row stops the report, with exit code 2 and an error on
standard error. Successful reconstruction returns 0.

The report exposes input count, duplicates removed, events outside the window,
and the selected events. An empty timeline means the supplied evidence contains
no selected events. Assess source completeness and clock accuracy separately
before drawing conclusions about an incident.

Keep real exports in a protected local workspace. The ignored `exports/` and
`reports/` directories are available for local work. The runtime reads files
and prints results without contacting external systems.

## Development

Use Python 3.10 or newer from the repository root.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest
python -m ruff check .
python -m ruff format --check .
python -m mypy --strict timeline
```

CI runs the validation checks on Python 3.10 and 3.13. The final
`ci-complete` check requires the validation matrix to succeed.

## Licence

[MIT](LICENSE).
