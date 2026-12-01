# Incident and evidence model

Use this reference when adapting exports or interpreting reports. Commands run
from the repository root and read local files. The [README](../README.md) contains
runnable synthetic examples; the [review process](review-process.md) explains how
to turn the resulting evidence into a reviewed postmortem.

## Shared input rules

JSON objects must contain exactly the fields specified below. Duplicate JSON
object keys are rejected before parsing records. Text fields are nonempty,
printable strings with surrounding whitespace trimmed; null is accepted only
where explicitly listed. Service and signature comparisons are case-sensitive.

Timestamps have seconds, up to six fractional digits, and an explicit offset,
for example `2026-01-02T10:10:00Z` or `2026-01-02T15:40:00+05:30`.
Naive dates, unknown offsets (`-00:00`), invalid calendar values, and UTC values
outside Python's supported date range are rejected. Output uses UTC offsets.
Durations are finite, nonnegative numbers; out-of-range windows fail validation.

Each source file is validated in full before filtering. Invalid or conflicting
records still fail when they belong to another service or fall outside a window.
Empty arrays are valid evidence and mean no selected records were supplied;
they do not establish that the source systems had no events.

## Evidence exports

Provide an array per source. All fields in each row are required.

| Source | Fields | Allowed state or status |
| --- | --- | --- |
| Alarm | `id`, `occurred_at`, `service`, `alarm`, `state` | `ALARM`, `OK`, `INSUFFICIENT_DATA` |
| Deployment | `id`, `occurred_at`, `service`, `revision`, `status` | `started`, `succeeded`, `failed`, `rolled_back` |
| Feature flag | `id`, `occurred_at`, `service`, `reference` | No state field |
| Configuration | `id`, `occurred_at`, `service`, `reference` | No state field |

Use a distinct ID per transition or deployment event. Repeated exports may
contain identical normalized records; these collapse and increase the duplicate
count. Two different normalized records with the same source kind and ID fail.
IDs are independent across source kinds, so a deployment, flag, and configuration
may share the same ID without becoming duplicates. The reference field points to
a change or audit record that reviewers can investigate; the tool does not fetch it.

## Time windows and selection

| Tool | Selection rule | Default or requirement |
| --- | --- | --- |
| Timeline | Start inclusive, end exclusive; all services | Explicit start earlier than end |
| Correlation | Both endpoints inclusive; exact selected service | 60 minutes before, 15 after anchor |
| Draft | Timeline and correlation use their own rules | Anchor inside the evidence window |
| Recurrence | Start inclusive, current instant exclusive; exact service and signature | 90 days of 24-hour UTC durations |
| Action backlog | Active items overdue strictly after due instant | Explicit `as_of`; no future updates |

Zero-width correlation matches the anchor instant. A zero-day recurrence window
has no matches because prior incidents must precede the current instant.
Fractional minutes and days are supported at Python datetime precision.

The timeline sorts by instant, source, and ID. Each row retains `source`,
`source_id`, `occurred_at`, `seconds_since_start`, `service`, and source `details`.
Its input count equals duplicates removed, outside-window records, and selected
rows combined. Replays outside the window are deduplicated before exclusion.

Correlation sorts by instant, change kind, and ID. Each candidate retains kind,
source ID, UTC time, signed seconds from the incident, before/simultaneous/after
relation, and source details. Input accounting partitions into duplicates,
other services, same-service records outside the window, and candidates.
Deployment status remains visible; the existence of an event does not establish
that a deployment changed the running service.

## Draft metadata

The incident metadata file is an object containing exactly these fields:

| Field | Meaning |
| --- | --- |
| `id` | Stable incident identifier |
| `title` | Human-readable incident title |
| `service` | Service used to select change candidates |
| `impact` | Confirmed text supplied by a reviewer, or null for unknown impact |
| `incident_at` | Anchor for change correlation |
| `window_start`, `window_end` | Timeline evidence window |

The anchor must satisfy `window_start <= incident_at < window_end` after UTC
normalization. A null impact produces an explicit pending assessment. The draft
uses [the Markdown template](../report/templates/postmortem.md), retains the
source service on timeline rows, and escapes Markdown and HTML in supplied data.
Contributing conditions, action owners, and due dates remain for human review.
The generator does not join an action registry or add recurrence conclusions to
the document automatically.

## Action snapshots

The action registry is an array of current snapshots, with exactly these fields:

| Fields | Contract |
| --- | --- |
| `id`, `incident_id`, `service`, `title` | Required printable text |
| `status` | `open`, `in_progress`, `done`, or `cancelled` |
| `owner` | Printable text or null; required for in-progress and done actions |
| `created_at`, `updated_at` | Required timestamps; update cannot precede creation |
| `due_at` | Timestamp or null; cannot precede creation |
| `completed_at` | Required for done actions and null for every other status |
| `verification` | Printable reference or result; required for done, otherwise may be null |

Completion must fall between creation and the latest update. Any update later
than the reporting instant fails, so historical reporting needs the snapshot
appropriate to that instant. An identical normalized replay collapses; conflicting
snapshots sharing an ID fail instead of selecting an implicit latest version.
The tool does not apply transitions or verify external completion evidence.

Active means open or in progress. Only active items can be overdue. Missing-owner
and missing-due counts include active items only. Output rows sort by ID and retain
snapshot fields plus an `overdue` flag. Reports include per-status counts, input
count, duplicates removed, and active backlog counts. Due exactly at `as_of` is
not yet overdue. Incident references are retained but not resolved against a
separate incident database.

The [Terraform contract](../actions.tf) accepts actions keyed by ID and emits an
ordered `action_snapshot` array. It checks basic types, status, text, and timestamps;
strict Python validation remains necessary. Terraform plans and tests use no
resources, providers, remote state, or cloud account.

## Recurrence records

The recurrence query is a separate object from draft metadata. It and each row
in the history array contain exactly `id`, `service`, `signature`, and
`occurred_at`. A team supplies a reviewed signature such as
`example-timeout-pattern`; the tool does not derive one from prose.

Matches share the normalized service and signature and lie inside the prior
window. The current incident ID is excluded. History with that ID must agree with
the query; conflicting IDs anywhere in history fail. Identical replays collapse.
Matches sort by UTC time and ID and retain ID, time, and age in seconds.

Exclusion categories are applied in this order: current ID, other service, other
signature, then outside-window time. Each unique incident belongs to one category
or is a match. Input count equals duplicates removed, all exclusions, and match
count combined. `repeated_pattern` means at least one distinct prior match. It
makes no causal claim and does not evaluate whether an action prevented recurrence.

## Limits of the evidence

Source completeness, clock accuracy, service naming, signatures, confirmed
impact, and action verification depend on the supplied exports and reviewers.
The tools do not collect live telemetry, discover missing sources, update ticket
systems, prove causality, or contact an external publication service. Keep original
exports, record how they were normalized, and revisit interpretations when new
evidence changes the incident model.
