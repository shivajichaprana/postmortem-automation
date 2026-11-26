# Postmortem automation

Local tools for reconstructing incident timelines from alarm and deployment
evidence. Use normalized JSON exports with stable source IDs and explicit
timestamp offsets. The runtime uses Python's standard library.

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
