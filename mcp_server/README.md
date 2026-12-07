# Clinic metrics MCP server

A read-only MCP server that lets an agent query this project's outputs,
`clinic_daily_metrics` and `booking_exceptions`, instead of the raw events.

| Name | Kind | What it returns |
| --- | --- | --- |
| `list_clinics` | tool | Each clinic in the mart with its first and last appointment date. |
| `get_clinic_metrics` | tool | One clinic's daily rows between two dates (`YYYY-MM-DD`, both inclusive). |
| `list_booking_exceptions` | tool | Excluded or approximated bookings, optionally filtered by reason or clinic. `limit` is 1 to 500, default 50. |
| `docs://metric-definitions` | resource | The column definitions from README.md and the judgement calls from NOTES.md. |

There's no free-form SQL. Each call opens its own read-only connection with
DuckDB's external access turned off, so the server can't write to the
warehouse or read any other file, including the raw events.

## Setup

The server has its own environment, kept apart from the dbt one. From the
repo root:

```bash
python3.12 -m venv mcp_server/.venv
mcp_server/.venv/bin/pip install -r mcp_server/requirements.txt
python run.py        # builds the warehouse the server reads
```

`mcp_server/requirements.txt` pins the same DuckDB version as `requirements.txt`. An
older DuckDB can't always open a warehouse written by a newer one, so if you
change one pin, change the other. A test checks they match.

## Tests

```bash
mcp_server/.venv/bin/python -m pytest mcp_server
```

The tests run against the real warehouse and `output/clinic_daily_metrics.csv`,
so run `python run.py` first.

## Using it with Claude Code

The server is registered at project scope in `.mcp.json`. Claude Code asks
you to approve it the first time you open the project. Run `/mcp` to check
it's connected.

**Start Claude Code from the repo root.** The paths in `.mcp.json` are
relative, and they've only been checked to work from there.

While `python run.py` is rebuilding the warehouse, the tools return an error
asking you to try again when it finishes.
