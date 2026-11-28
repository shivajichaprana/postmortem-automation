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

## Correlate changes

Use deployment, feature-flag, and configuration exports to find temporal
candidates near a reported incident.

```sh
python3 -m correlate.changes \
  --deploys examples/deploys.json --flags examples/flags.json \
  --configuration examples/configuration.json --service example-api \
  --incident-at 2026-01-02T10:10:00Z --before-minutes 60 --after-minutes 15
```

Deployment records use the timeline evidence contract above. Each flag or
configuration record contains exactly `id`, `occurred_at`, `service`, and
`reference`. The reference identifies the change or audit record for later
investigation. Supply empty arrays for sources with no evidence.

The default window is 60 minutes before and 15 minutes after the incident.
Both correlation boundaries are inclusive, and zero-width windows select only
the exact incident instant. Durations must be finite and nonnegative.
Each candidate includes its source ID, change kind, details, signed time
offset, and whether it occurred before, after, or simultaneously with the
incident. The report uses exact service identity after trimming whitespace.

Candidates are listed chronologically with deterministic kind and ID
tie-breakers. Review source completeness, clock accuracy, and the actual
effect of a change when evaluating possible causes. Proximity alone cannot
establish causality. Deployment statuses remain visible so a reviewer can
distinguish a started, succeeded, failed, or rolled-back deployment event.

Identical source replays are counted and collapsed. Conflicting records with
the same change kind and ID stop the report even if they would otherwise fall
outside the selected service or time window. Counts expose duplicates, other
services, and same-service changes outside the window. The tool reuses the
timeline timestamp and JSON validation rules, including error exit code 2.

## Draft a postmortem

Generate a Markdown document from incident metadata and the same local evidence
exports. The included inputs are synthetic.

```sh
python3 -m report.draft \
  --incident examples/incident.json \
  --alarms examples/alarms.json --deploys examples/deploys.json \
  --flags examples/flags.json --configuration examples/configuration.json
```

The incident file is an object containing exactly `id`, `title`, `service`,
`impact`, `incident_at`, `window_start`, and `window_end`. IDs, title, and service
must be nonempty printable strings. Impact is either confirmed text supplied
by the reviewer or `null`, which leaves an explicit pending assessment.
Timestamps use the evidence contract above, and the incident anchor must be
inside the start-inclusive, end-exclusive evidence window.

The timeline preserves all selected source services and event identities.
Change candidates match the incident service and use the separate inclusive
correlation window; adjust it with `--before-minutes` and `--after-minutes`.
Both sections retain accounting for excluded and duplicate events. Markdown
and HTML characters in supplied text are escaped before insertion.

The template in `report/templates/postmortem.md` leaves contributing conditions
unconfirmed and action owners and due dates unassigned. Review evidence,
impact, system improvements, and sensitive details with the responding team
before sharing. The generator does not infer causes from nearby changes.
It prints the complete document to standard output after validation. Invalid
metadata or evidence produces an error on standard error and exit code 2,
without a partial document. Redirect successful output to a protected local
file when needed.

## Development

Use Python 3.10 or newer from the repository root.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest
python -m ruff check .
python -m ruff format --check .
python -m mypy --strict timeline correlate report
```

CI runs the validation checks on Python 3.10 and 3.13. The final
`ci-complete` check requires the validation matrix to succeed.

## Licence

[MIT](LICENSE).
