.DEFAULT_GOAL := help

PYTHON ?= python3
ALARMS ?= examples/alarms.json
DEPLOYS ?= examples/deploys.json
FLAGS ?= examples/flags.json
CONFIGURATION ?= examples/configuration.json
INCIDENT ?= examples/incident.json
SERVICE ?= example-api
INCIDENT_AT ?= 2026-01-02T10:10:00Z
WINDOW_START ?= 2026-01-02T10:00:00Z
WINDOW_END ?= 2026-01-02T11:00:00Z
BEFORE_MINUTES ?= 60
AFTER_MINUTES ?= 15
ACTIONS ?= examples/actions.json
AS_OF ?= 2026-01-06T12:00:00Z
RECURRENCE_INCIDENT ?= examples/recurrence-incident.json
HISTORY ?= examples/incident-history.json
LOOKBACK_DAYS ?= 90
REVIEWED_REPORT ?=
PUBLISH_DIR ?= reports/published

.PHONY: help reconstruct correlate draft track recurrence validate publish

help:
	@printf '%s\n' \
	  'reconstruct  Print the evidence timeline as JSON' \
	  'correlate    Print same-service change candidates as JSON' \
	  'draft        Print a Markdown draft for team review' \
	  'track        Print current action backlog accounting as JSON' \
	  'recurrence   Print reviewed-signature matches as JSON' \
	  'validate     Run Terraform checks, tests, lint, format and types' \
	  'publish      Export REVIEWED_REPORT locally without overwriting a file' \
	  'Defaults use synthetic examples. Override variables with NAME=value.'

reconstruct:
	@"$(PYTHON)" -m timeline.reconstruct \
	  --alarms "$(ALARMS)" --deploys "$(DEPLOYS)" \
	  --from "$(WINDOW_START)" --to "$(WINDOW_END)"

correlate:
	@"$(PYTHON)" -m correlate.changes \
	  --deploys "$(DEPLOYS)" --flags "$(FLAGS)" --configuration "$(CONFIGURATION)" \
	  --service "$(SERVICE)" --incident-at "$(INCIDENT_AT)" \
	  --before-minutes "$(BEFORE_MINUTES)" --after-minutes "$(AFTER_MINUTES)"

draft:
	@"$(PYTHON)" -m report.draft \
	  --incident "$(INCIDENT)" --alarms "$(ALARMS)" --deploys "$(DEPLOYS)" \
	  --flags "$(FLAGS)" --configuration "$(CONFIGURATION)" \
	  --before-minutes "$(BEFORE_MINUTES)" --after-minutes "$(AFTER_MINUTES)"

track:
	@"$(PYTHON)" -m actions.track --actions "$(ACTIONS)" --as-of "$(AS_OF)"

recurrence:
	@"$(PYTHON)" -m actions.recurrence \
	  --incident "$(RECURRENCE_INCIDENT)" --history "$(HISTORY)" \
	  --lookback-days "$(LOOKBACK_DAYS)"

validate:
	@terraform fmt -check -recursive
	@terraform init -backend=false -input=false -no-color
	@terraform validate -no-color
	@"$(PYTHON)" -m pytest -q --strict-config --strict-markers
	@"$(PYTHON)" -m ruff check .
	@"$(PYTHON)" -m ruff format --check .
	@"$(PYTHON)" -m mypy --strict timeline correlate report actions

# Export only an explicitly selected reviewed file. No network or deployment step.
# The temporary copy and final hard link share a filesystem, preserving the old
# destination on errors and making the new file visible only after copying ends.
publish:
	@test -n "$(REVIEWED_REPORT)" || { printf '%s\n' 'Set REVIEWED_REPORT to your reviewed Markdown file.' >&2; exit 2; }
	@test -f "$(REVIEWED_REPORT)" && test -s "$(REVIEWED_REPORT)" || { printf '%s\n' 'The reviewed report must be a nonempty regular file.' >&2; exit 2; }
	@mkdir -p "$(PUBLISH_DIR)"
	@set -eu; \
	  destination="$(PUBLISH_DIR)/postmortem.md"; \
	  if test -e "$$destination" || test -L "$$destination"; then \
	    printf '%s\n' 'Destination exists; choose a new PUBLISH_DIR.' >&2; exit 2; \
	  fi; \
	  temporary=$$(mktemp "$(PUBLISH_DIR)/.postmortem.XXXXXX"); \
	  trap 'rm -f "$$temporary"' 0; \
	  trap 'exit 1' 1 2 3 15; \
	  cat < "$(REVIEWED_REPORT)" > "$$temporary"; \
	  "$(PYTHON)" -c 'import os, sys; os.link(sys.argv[1], sys.argv[2])' "$$temporary" "$$destination"; \
	  printf '%s\n' "$$destination"
