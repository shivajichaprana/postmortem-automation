# Postmortem automation

Reconstruct incident evidence, draft a blameless review, track action snapshots,
and investigate recurring patterns using local JSON exports. Python runtime
commands use only the standard library and make no external requests.

## Quick start

Use Python 3.10 or newer from the repository root. This synthetic example prints
a complete Markdown draft without installing any packages:

```sh
python3 -m report.draft \
  --incident examples/incident.json \
  --alarms examples/alarms.json --deploys examples/deploys.json \
  --flags examples/flags.json --configuration examples/configuration.json
```

The draft preserves source identities and leaves impact and contributing
conditions for review. Nearby changes are investigation candidates; their timing
does not establish a cause. All files in `examples/` contain synthetic data.

## Tools and data flow

| Command module | Input | Output |
| --- | --- | --- |
| `timeline.reconstruct` | Alarms, deployments, evidence window | Ordered UTC evidence timeline |
| `correlate.changes` | Deployments, flags, configuration, incident anchor | Same-service temporal candidates |
| `report.draft` | Incident metadata and the four evidence exports | Markdown draft for team review |
| `actions.track` | Current action snapshots and reporting instant | Status, overdue, and ownership accounting |
| `actions.recurrence` | Current incident, reviewed signature, prior incidents | Exact-pattern matches and exclusions |

Read the [incident model](docs/incident-model.md) for exact JSON fields, identity
rules, time boundaries, and output accounting. Follow the
[review process](docs/review-process.md) to validate impact, investigate conditions,
and agree verifiable improvements before sharing a report.

## Reconstruct and correlate

```sh
python3 -m timeline.reconstruct \
  --alarms examples/alarms.json --deploys examples/deploys.json \
  --from 2026-01-02T10:00:00Z --to 2026-01-02T11:00:00Z

python3 -m correlate.changes \
  --deploys examples/deploys.json --flags examples/flags.json \
  --configuration examples/configuration.json --service example-api \
  --incident-at 2026-01-02T10:10:00Z --before-minutes 60 --after-minutes 15
```

The timeline includes its start and excludes its end, across all source services.
Correlation matches one service and includes both boundaries of its separate
window. Do not interpret these as interchangeable filters.

## Track actions and investigate recurrence

```sh
python3 -m actions.track \
  --actions examples/actions.json --as-of 2026-01-06T12:00:00Z

python3 -m actions.recurrence \
  --incident examples/recurrence-incident.json \
  --history examples/incident-history.json --lookback-days 90
```

Action tracking reads a current snapshot; it does not update an issue tracker.
Done actions need supplied completion evidence, which reviewers must verify.
Recurrence uses an explicit, case-sensitive service and signature match. The
recurrence incident schema differs from the draft metadata schema. A match does
not prove a shared cause or that an action failed.

## Makefile helpers

With GNU Make installed, the [Makefile](Makefile) wraps the same commands. Defaults
use the synthetic examples; runtime results print to standard output.

```sh
make help
make reconstruct
make draft
make validate PYTHON=.venv/bin/python
```

`make correlate`, `make track`, and `make recurrence` expose the remaining tools.
Set `PYTHON` to one interpreter path. Override inputs and time windows explicitly,
for example `make reconstruct ALARMS="exports/alarm export.json"`. The variables
at the top of the Makefile list all defaults, including the fixed synthetic
reporting instant; set `AS_OF` to the intended instant for real action snapshots.
Draft metadata determines its timeline window and correlation service/anchor;
`WINDOW_START`, `WINDOW_END`, `SERVICE`, and `INCIDENT_AT` apply to the standalone
reconstruction and correlation targets.

After team review, save the edited Markdown as a separate file. To create a local
copy for sharing through your team's chosen channel:

```sh
make publish REVIEWED_REPORT=reports/postmortem-reviewed.md
```

`publish` requires an explicit nonempty source file and writes
`reports/published/postmortem.md`. Set `PUBLISH_DIR` to choose another destination
directory. Copying finishes before the destination becomes visible, and an
existing destination is never overwritten. Choose a fresh directory for each
revision. The target copies bytes supplied by the caller; it cannot verify that
the document was reviewed or redacted. It makes no external request, creates no
Git tag or release, and deploys nothing.

## Local data and errors

Adapt vendor exports to the documented JSON contracts. Stable IDs identify
individual events or snapshots. Exact normalized replays collapse; conflicts,
missing or unexpected fields, duplicate JSON keys, and invalid timestamps stop
processing. Valid timestamps have seconds and an explicit offset; results use UTC.

Commands return 0 on success. Invalid data or unreadable inputs return 2, write an
error to standard error, and emit no partial report on standard output. Shell
redirection can still create or truncate a destination before a command runs;
write to a temporary file first when preserving an earlier report matters.

Keep real exports and reports in a protected local workspace. The ignored
`exports/` and `reports/` directories are available for local work; ignoring a
file does not redact its contents or prevent an explicit upload. Review evidence
and sensitive details before sharing any generated document.

`actions.tf` is a provider-free variable/output contract for registry integrations.
It creates no resources and uses no remote backend. Its planned output is tested
against the Python tracker. Python remains the strict validator for chronology,
printable text, exact fields, duplicate IDs, and reporting-time rules. Terraform
object conversion may discard extra attributes; validate original exports too.

## Development and validation

Use Python 3.10 or newer and Terraform 1.5.x. CI pins Terraform 1.5.7. Development
tools are pinned in `requirements-dev.txt`; they are unnecessary for runtime use.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
terraform fmt -check
terraform init -backend=false -input=false
terraform validate
python -m pytest -q --strict-config --strict-markers
python -m ruff check .
python -m ruff format --check .
python -m mypy --strict timeline correlate report actions
```

Tests cover source validation, ordering, duplicate conflicts, fractional time
boundaries, recurrence exclusions, draft escaping, action completion evidence,
CLI error handling, and the provider-free registry round trip. No Terraform apply
or cloud credentials are required. There are no external provider dependencies
requiring a Terraform lockfile.

CI runs the full suite on Python 3.10 and 3.13, plus separate quality and documented
CLI pipeline jobs. The final `ci-complete` check requires all three job groups to
succeed. When contributing, include synthetic regression evidence for behavior
changes, run these checks, and update the relevant contract or review guidance.

## Licence

[MIT](LICENSE).
