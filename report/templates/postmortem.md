# Postmortem draft — $title

Draft for team review.

## Incident context

- Incident ID — $incident_id
- Service — $service
- Incident anchor — $incident_at
- Evidence window — $evidence_window

## Impact

$impact

## Evidence timeline

Rows preserve their source service and event identity. The evidence window
includes its start and excludes its end.

$timeline

Timeline accounting — $timeline_counts

## Changes for investigation

Candidates match the incident service and the inclusive correlation window
$change_window. Temporal proximity alone cannot establish a cause.

$changes

Change accounting — $change_counts

## Contributing conditions

To be established during review. Explain the system conditions, available
information, detection, and recovery path using verified evidence.

## Response and learning

- What helped responders detect and reduce the impact?
- Which information, safeguards, or recovery options would improve the response?
- Which assumptions still need validation, and what evidence would resolve them?

## Follow-up actions

| Action | Owner | Due date | Verification |
| --- | --- | --- | --- |
| To be agreed during review | Unassigned | Unscheduled | Define an observable completion check |

## Review checklist

- Confirm impact and incident timestamps against the source systems.
- Review export completeness, clock accuracy, and unresolved hypotheses.
- Agree system improvements and action ownership with the responding team.
- Review sensitive operational details before sharing the document.
