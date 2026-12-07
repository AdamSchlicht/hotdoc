#!/usr/bin/env python3
"""A read-only MCP server over this project's marts.

Lets an agent query clinic_daily_metrics and booking_exceptions, and read the
metric definitions, without touching the raw events. Runs over stdio:

    mcp_server/.venv/bin/python mcp_server/server.py
"""
import datetime as dt
import re
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import duckdb
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ResourceError, ToolError
from mcp.types import ToolAnnotations

# Resolved from this file, not the working directory, so the server works
# wherever it's launched from.
ROOT = Path(__file__).resolve().parent.parent
WAREHOUSE = ROOT / "dbt_project" / "warehouse.duckdb"
README = ROOT / "README.md"
NOTES = ROOT / "NOTES.md"

# The reasons documented in booking_exceptions.yml. test_server.py fails if the
# table ever holds one that isn't listed here.
EXCEPTION_REASONS = frozenset({
    "no_appointment_time",
    "unknown_timezone",
    "no_first_made_time",
    "approximated_lead_time",
})
DEFAULT_LIMIT = 50
MAX_LIMIT = 500
# fromisoformat alone also accepts forms like 20260310.
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")

READ_ONLY = ToolAnnotations(
    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False,
)

app = MCPServer(
    "clinic-metrics",
    instructions=(
        "Read-only access to the clinic_daily_metrics and booking_exceptions marts. "
        "Call list_clinics first to find clinic IDs and their date ranges. "
        "Read docs://metric-definitions for what each column means and the "
        "judgement calls behind them."
    ),
)


@contextmanager
def connect():
    # A new read-only connection per call, closed straight after, so run.py can
    # delete and rebuild the warehouse between calls.
    if not WAREHOUSE.exists():
        raise ToolError("The warehouse hasn't been built. Run `python run.py` first.")
    try:
        # Without enable_external_access off, a connection could still read
        # any file on disk, including the raw events with patient IDs.
        con = duckdb.connect(
            str(WAREHOUSE), read_only=True, config={"enable_external_access": False},
        )
    except duckdb.IOException as e:
        # dbt holds a write lock on the file while run.py rebuilds it.
        if "lock" in str(e).lower():
            raise ToolError(
                "The warehouse is being rebuilt by `python run.py`. Try again when it finishes."
            ) from e
        raise
    try:
        # DuckDB returns timestamps in the machine's timezone by default; the
        # raw data is UTC, so keep it that way.
        con.execute("set TimeZone = 'UTC'")
        yield con
    finally:
        con.close()


def fetch(con, sql, params):
    cursor = con.execute(sql, params)
    columns = [d[0] for d in cursor.description]
    return [
        # date also covers datetime.
        {c: v.isoformat() if isinstance(v, dt.date) else v for c, v in zip(columns, row)}
        for row in cursor.fetchall()
    ]


def parse_date(name, value):
    if DATE_PATTERN.fullmatch(value):
        try:
            return dt.date.fromisoformat(value)
        except ValueError:
            pass  # Right shape, but not a real date, e.g. 2026-02-30.
    raise ToolError(f"{name} must be a real date in YYYY-MM-DD format, got {value!r}.")


@app.tool(annotations=READ_ONLY)
def list_clinics() -> dict[str, Any]:
    """List every clinic in clinic_daily_metrics with its first and last appointment date."""
    with connect() as con:
        clinics = fetch(con, """
            select
                clinic_id,
                min(appointment_date) as first_date,
                max(appointment_date) as last_date
            from clinic_daily_metrics
            group by clinic_id
            order by clinic_id
        """, [])
    return {"clinics": clinics}


@app.tool(annotations=READ_ONLY)
def get_clinic_metrics(clinic_id: str, start_date: str, end_date: str) -> dict[str, Any]:
    """Daily metrics for one clinic between two dates (YYYY-MM-DD), both inclusive.

    Dates are the clinic's local calendar dates. An unknown clinic is an error;
    a known clinic with no rows in the range returns an empty list.
    """
    start = parse_date("start_date", start_date)
    end = parse_date("end_date", end_date)
    if start > end:
        raise ToolError(f"start_date {start_date} is after end_date {end_date}.")

    with connect() as con:
        known = con.execute(
            "select 1 from clinic_daily_metrics where clinic_id = ? limit 1", [clinic_id]
        ).fetchone()
        if known is None:
            raise ToolError(
                f"Unknown clinic_id {clinic_id!r}: it has no rows in clinic_daily_metrics. "
                "list_clinics shows the clinics that do."
            )
        rows = fetch(con, """
            select
                clinic_id,
                appointment_date,
                total_bookings,
                cancelled,
                attended,
                no_shows,
                no_show_rate,
                avg_lead_time_days
            from clinic_daily_metrics
            where clinic_id = ?
                and appointment_date between ? and ?
            order by appointment_date
        """, [clinic_id, start, end])
    return {"rows": rows}


@app.tool(annotations=READ_ONLY)
def list_booking_exceptions(
    reason: str | None = None,
    clinic_id: str | None = None,
    limit: int = DEFAULT_LIMIT,
) -> dict[str, Any]:
    """Bookings that clinic_daily_metrics leaves out or approximates, sorted by booking_id.

    reason is one of no_appointment_time, unknown_timezone, no_first_made_time
    (all excluded from the mart) or approximated_lead_time (kept, with an
    approximate lead time). limit is 1 to 500, default 50. total_matching is the
    count before the limit, so a result can be checked for truncation.
    """
    if reason is not None and reason not in EXCEPTION_REASONS:
        raise ToolError(
            f"Unknown reason {reason!r}. Use one of: {', '.join(sorted(EXCEPTION_REASONS))}."
        )
    if not 1 <= limit <= MAX_LIMIT:
        raise ToolError(f"limit must be between 1 and {MAX_LIMIT}, got {limit}.")

    # Only these fixed fragments are joined into the SQL; the values themselves
    # always go in as parameters.
    filters, params = [], []
    if reason is not None:
        filters.append("exception_reason = ?")
        params.append(reason)
    if clinic_id is not None:
        filters.append("clinic_id = ?")
        params.append(clinic_id)
    where = f"where {' and '.join(filters)}" if filters else ""

    with connect() as con:
        total = con.execute(f"select count(*) from booking_exceptions {where}", params).fetchone()[0]
        rows = fetch(con, f"""
            select
                booking_id,
                clinic_id,
                exception_reason,
                is_excluded,
                appointment_start_at,
                lead_time_days
            from booking_exceptions
            {where}
            order by booking_id
            limit ?
        """, [*params, limit])
    return {"total_matching": total, "rows": rows}


def section(path, heading):
    # From the heading to the next heading of the same or a higher level, read
    # fresh each time so the resource never drifts from the files.
    lines = path.read_text().splitlines()
    try:
        start = lines.index(heading)
    except ValueError:
        raise ResourceError(f"{path.name} has no {heading!r} heading.") from None
    level = len(heading) - len(heading.lstrip("#"))
    end = next(
        (i for i in range(start + 1, len(lines))
         if re.match(rf"#{{1,{level}}} ", lines[i])),
        len(lines),
    )
    return "\n".join(lines[start:end]).strip()


@app.resource(
    "docs://metric-definitions",
    name="metric-definitions",
    description="Column definitions from README.md and the judgement calls from NOTES.md.",
    mime_type="text/markdown",
)
def metric_definitions() -> str:
    return "\n\n".join([
        "<!-- From README.md -->",
        section(README, "## What to build"),
        "<!-- From NOTES.md -->",
        section(NOTES, "## Judgement calls and assumptions"),
    ])


if __name__ == "__main__":
    app.run("stdio")
