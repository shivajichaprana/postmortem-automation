# Reviewing an incident

Use this procedure after an incident has been stabilized and local evidence
exports are available. The goal is an accurate account of system conditions and
useful, verifiable improvements. The [incident model](incident-model.md) defines
input contracts and time boundaries; the [README](../README.md) shows commands.

## Prepare evidence

1. Preserve source exports in a protected workspace. Record their origin, export
   time, selected interval, timezone, and any known gaps or clock uncertainty in
   the team's incident record. Keep these notes with the original evidence.
2. Normalize vendor data into the alarm, deployment, flag, and configuration
   arrays. Use stable event IDs, distinct IDs per transition, consistent service
   names, and explicit timestamp offsets. Do not remove conflicting replays just
   to make a report pass; resolve their provenance first.
3. Choose the timeline window and incident anchor using source evidence. The
   timeline includes all services in its half-open interval. Correlation uses a
   separate inclusive window for the selected service; record why that interval
   is appropriate for this investigation.
4. Populate draft metadata. Use null when impact is unconfirmed. Supply empty
   arrays when a source has no exported evidence and record the completeness
   limit separately; an empty export is not proof that nothing happened.

## Reconstruct and investigate

Run timeline reconstruction and inspect timestamps, source IDs, status changes,
and accounting before reading a generated narrative. Investigate unexpected
exclusions, duplicate counts, and service mismatches against original exports.
Keep validation errors visible; the commands emit no partial report on failure.
If an earlier report must be preserved, generate a replacement into a temporary
file and replace it only after the command succeeds.

Review change candidates with the responding team. A nearby deployment or flag
change is a question to investigate. Establish whether it took effect, how it
could influence the service, which observations support that explanation, and
what alternative explanations remain. Distinguish observed events, supported
interpretations, and unresolved hypotheses in the final document.

## Review the draft together

Generate the Markdown draft, then edit a separate working copy. Keep a record of
substantive corrections and their evidence. Generated sections are a starting
point; the tool cannot decide when the incident narrative is ready to share.

| Topic | Review outcome |
| --- | --- |
| Impact | Confirm affected functions, duration, scope, and supporting observations; retain uncertainty where unresolved |
| Timeline | Reconcile event identities, clock accuracy, response steps, and detection/recovery times |
| Conditions | Explain system behavior, available information, safeguards, and recovery options using evidence |
| Learning | Identify what helped and which information or controls would improve the response |
| Sensitive details | Review operational data, identities, references, and access restrictions for the intended audience |

Describe decisions using the information and constraints available at the time.
Ask which system conditions made an outcome possible and what would make recovery
more effective. Avoid assigning personal blame or presenting temporal proximity
as proof of cause. If the evidence cannot establish a condition, say what remains
unknown and what observation could resolve it.

## Agree actions and verify completion

Agree a concrete improvement, responsible team or owner, due time, and observable
completion check. Add its stable ID and incident reference to the source registry.
Export current snapshots and use `actions.track` with an explicit reporting
instant to inspect overdue, unassigned, and unscheduled active work.

The tracker reads snapshots; status updates occur in the team's source system.
Move to in-progress only with an owner. Record completion time and a nonempty
verification reference or result before marking an item done. Independently check
that evidence during review: a nonempty reference passing validation does not
prove that the improvement worked. Record cancellation rationale in the source
system when an item is no longer appropriate; cancelled items have no completion
timestamp and are excluded from active backlog counts.

Recheck overdue and unowned work at the team's agreed cadence. Retain older
snapshots if historical reporting is needed; do not report a newer snapshot as if
its updates existed at an earlier `as_of` instant.

## Check recurring patterns

Assign or confirm a reviewed service/signature pair for the incident. Use the
separate recurrence query schema and a history export, then inspect matched IDs,
ages, and exclusions. Same-time and future events do not count as prior incidents.
Replays do not increase the match count.

Compare supporting evidence across matched incidents before deciding that the
same mechanism recurred. A matching signature alone does not prove a shared root
cause or the failure of a previous action. If a signature or service mapping
changes, preserve that decision and rerun the investigation with the revised
normalized records.

## Share and revisit

Review the final document with the responding team and confirm the intended
audience. Preserve original evidence separately and share only the details that
belong in that audience's incident record. This repository's commands do not
upload reports, publish a website, or update an external ticket system.

For a local export after review, run `make publish` with `REVIEWED_REPORT` pointing
to the edited file. It creates a copy under `reports/published/`, or a directory
selected with `PUBLISH_DIR`. It does not inspect content for review completion or
redaction, and it cannot upload the report. Existing destinations are preserved;
use a new directory for a revision. See the [Makefile guide](../README.md#makefile-helpers).

When new evidence changes an interpretation, produce a revised document from the
retained exports, note the correction, and update affected actions in their source
system. Preserve the previous reviewed version and its completion evidence so the
team can understand what changed and why.
