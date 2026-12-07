"""Tests for the clinic metrics MCP server, against the real warehouse.

Run from the repo root, after `python run.py`:

    mcp/.venv/bin/python -m pytest mcp

Every expected value comes from the warehouse or output/clinic_daily_metrics.csv
at test time, so the tests hold for any dataset the pipeline builds.
"""
import csv
import datetime as dt
import hashlib
import re
import subprocess
import sys
import uuid
from pathlib import Path

import duckdb
import pytest

import server
from mcp import Client, StdioServerParameters

ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "output" / "clinic_daily_metrics.csv"
METRIC_COLUMNS = [
    "clinic_id", "appointment_date", "total_bookings", "cancelled",
    "attended", "no_shows", "no_show_rate", "avg_lead_time_days",
]
EXCEPTION_COLUMNS = [
    "booking_id", "clinic_id", "exception_reason", "is_excluded",
    "appointment_start_at", "lead_time_days",
]


# --- fixtures and helpers ---------------------------------------------------

@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="session", autouse=True)
def built_outputs():
    # Fail, not skip: a missing warehouse would otherwise look like a pass.
    for path in (server.WAREHOUSE, CSV):
        if not path.exists():
            pytest.fail(f"{path} is missing. Run `python run.py` first.")


@pytest.fixture
def db():
    # The tests' own connection, independent of the server's helper, used to
    # work out what each tool should return. DuckDB refuses two connections to
    # one file with different settings in the same process, so match the server's.
    con = duckdb.connect(
        str(server.WAREHOUSE), read_only=True, config={"enable_external_access": False},
    )
    yield con
    con.close()


async def call(name, args=None):
    async with Client(server.app) as client:
        return await client.call_tool(name, args or {})


async def ok(name, args=None):
    result = await call(name, args)
    assert not result.is_error, result.content[0].text
    return result.structured_content


async def error(name, args=None):
    result = await call(name, args)
    assert result.is_error, f"{name}({args}) should have failed"
    return result.content[0].text


def unknown_clinic_id(db):
    known = {r[0] for r in db.execute("select distinct clinic_id from clinic_daily_metrics").fetchall()}
    while (candidate := f"no-such-clinic-{uuid.uuid4().hex[:8]}") in known:
        pass
    return candidate


def iso(d):
    return d.isoformat()


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --- environment ---------------------------------------------------------------

def test_mcp_resolves_to_the_installed_sdk_not_this_folder():
    import mcp
    assert "site-packages" in Path(mcp.__file__).parts


def test_duckdb_pin_matches_the_pipeline():
    def pin(path):
        match = re.search(r"^duckdb==(\S+)", path.read_text(), re.MULTILINE)
        assert match, f"no duckdb pin in {path}"
        return match.group(1)

    assert pin(ROOT / "mcp" / "requirements.txt") == pin(ROOT / "requirements.txt")


@pytest.mark.anyio
async def test_exactly_three_read_only_tools_and_one_resource():
    async with Client(server.app) as client:
        tools = (await client.list_tools()).tools
        resources = (await client.list_resources()).resources
    assert sorted(t.name for t in tools) == [
        "get_clinic_metrics", "list_booking_exceptions", "list_clinics",
    ]
    assert all(t.annotations.read_only_hint for t in tools)
    assert [str(r.uri) for r in resources] == ["docs://metric-definitions"]


# --- list_clinics --------------------------------------------------------------

@pytest.mark.anyio
async def test_list_clinics_matches_the_mart(db):
    expected = [
        {"clinic_id": c, "first_date": iso(first), "last_date": iso(last)}
        for c, first, last in db.execute(
            "select clinic_id, min(appointment_date), max(appointment_date) "
            "from clinic_daily_metrics group by 1 order by 1"
        ).fetchall()
    ]
    assert (await ok("list_clinics"))["clinics"] == expected


# --- get_clinic_metrics --------------------------------------------------------

@pytest.mark.anyio
async def test_get_clinic_metrics_matches_the_output_csv():
    with CSV.open(newline="") as f:
        row = next(csv.DictReader(f))

    rows = (await ok("get_clinic_metrics", {
        "clinic_id": row["clinic_id"],
        "start_date": row["appointment_date"],
        "end_date": row["appointment_date"],
    }))["rows"]

    assert len(rows) == 1
    got = rows[0]
    assert list(got) == METRIC_COLUMNS
    assert got["clinic_id"] == row["clinic_id"]
    assert got["appointment_date"] == row["appointment_date"]
    for col in ("total_bookings", "cancelled", "attended", "no_shows"):
        assert got[col] == int(row[col]), col
    for col in ("no_show_rate", "avg_lead_time_days"):
        # The CSV writes a null as an empty field.
        if row[col] == "":
            assert got[col] is None, col
        else:
            assert got[col] == pytest.approx(float(row[col])), col


@pytest.mark.anyio
async def test_get_clinic_metrics_full_range_returns_every_row_in_date_order(db):
    clinic_id, first, last, n = db.execute(
        "select clinic_id, min(appointment_date), max(appointment_date), count(*) "
        "from clinic_daily_metrics group by 1 order by 1 limit 1"
    ).fetchone()
    rows = (await ok("get_clinic_metrics", {
        "clinic_id": clinic_id, "start_date": iso(first), "end_date": iso(last),
    }))["rows"]
    dates = [r["appointment_date"] for r in rows]
    assert len(rows) == n
    assert dates == sorted(dates)
    assert {r["clinic_id"] for r in rows} == {clinic_id}


@pytest.mark.anyio
async def test_get_clinic_metrics_range_with_no_rows_is_empty_not_an_error(db):
    clinic_id, first = db.execute(
        "select clinic_id, min(appointment_date) from clinic_daily_metrics "
        "group by 1 order by 1 limit 1"
    ).fetchone()
    before = first - dt.timedelta(days=1)
    rows = (await ok("get_clinic_metrics", {
        "clinic_id": clinic_id,
        "start_date": iso(before - dt.timedelta(days=30)),
        "end_date": iso(before),
    }))["rows"]
    assert rows == []


@pytest.mark.anyio
async def test_get_clinic_metrics_unknown_clinic_is_an_error(db):
    message = await error("get_clinic_metrics", {
        "clinic_id": unknown_clinic_id(db),
        "start_date": "2000-01-01", "end_date": "2000-01-02",
    })
    assert "unknown clinic_id" in message.lower()


@pytest.mark.anyio
async def test_clinic_id_is_never_run_as_sql():
    # If this were pasted into the SQL, it would match every clinic.
    message = await error("get_clinic_metrics", {
        "clinic_id": "x' or '1'='1",
        "start_date": "2000-01-01", "end_date": "2100-01-01",
    })
    assert "unknown clinic_id" in message.lower()


@pytest.mark.anyio
@pytest.mark.parametrize("bad", ["2026-13-01", "2026-02-30", "2026/03/10", "20260310", "", "yesterday"])
async def test_get_clinic_metrics_rejects_a_bad_date(db, bad):
    clinic_id = db.execute("select min(clinic_id) from clinic_daily_metrics").fetchone()[0]
    for args in (
        {"start_date": bad, "end_date": "2026-01-01"},
        {"start_date": "2026-01-01", "end_date": bad},
    ):
        message = await error("get_clinic_metrics", {"clinic_id": clinic_id, **args})
        assert "YYYY-MM-DD" in message


@pytest.mark.anyio
async def test_get_clinic_metrics_rejects_start_after_end(db):
    clinic_id = db.execute("select min(clinic_id) from clinic_daily_metrics").fetchone()[0]
    message = await error("get_clinic_metrics", {
        "clinic_id": clinic_id, "start_date": "2026-01-02", "end_date": "2026-01-01",
    })
    assert "after" in message


@pytest.mark.anyio
async def test_get_clinic_metrics_dates_are_required(db):
    clinic_id = db.execute("select min(clinic_id) from clinic_daily_metrics").fetchone()[0]
    await error("get_clinic_metrics", {"clinic_id": clinic_id})


# --- list_booking_exceptions ---------------------------------------------------

@pytest.mark.anyio
async def test_list_booking_exceptions_defaults_to_50_sorted_by_booking_id(db):
    total = db.execute("select count(*) from booking_exceptions").fetchone()[0]
    result = await ok("list_booking_exceptions")
    rows = result["rows"]
    assert result["total_matching"] == total
    assert len(rows) == min(total, 50)
    ids = [r["booking_id"] for r in rows]
    assert ids == sorted(ids)
    for r in rows:
        assert list(r) == EXCEPTION_COLUMNS
        # Raw timestamps are UTC, whatever timezone the machine is set to.
        if r["appointment_start_at"] is not None:
            assert r["appointment_start_at"].endswith("+00:00")


@pytest.mark.anyio
@pytest.mark.parametrize("reason", sorted(server.EXCEPTION_REASONS))
async def test_list_booking_exceptions_filters_by_reason(db, reason):
    # A documented reason with no rows in this dataset gives an empty list.
    total = db.execute(
        "select count(*) from booking_exceptions where exception_reason = ?", [reason]
    ).fetchone()[0]
    result = await ok("list_booking_exceptions", {"reason": reason, "limit": 500})
    assert result["total_matching"] == total
    assert {r["exception_reason"] for r in result["rows"]} <= {reason}


@pytest.mark.anyio
async def test_list_booking_exceptions_filters_by_clinic(db):
    found = db.execute(
        "select clinic_id, count(*) from booking_exceptions "
        "where clinic_id is not null group by 1 order by 1 limit 1"
    ).fetchone()
    if found is None:
        pytest.skip("no exception in this dataset has a clinic_id")
    clinic_id, total = found
    result = await ok("list_booking_exceptions", {"clinic_id": clinic_id, "limit": 500})
    assert result["total_matching"] == total
    assert {r["clinic_id"] for r in result["rows"]} == {clinic_id}


@pytest.mark.anyio
async def test_list_booking_exceptions_limit_bounds(db):
    total = db.execute("select count(*) from booking_exceptions").fetchone()[0]
    assert len((await ok("list_booking_exceptions", {"limit": 1}))["rows"]) == min(total, 1)
    assert len((await ok("list_booking_exceptions", {"limit": 500}))["rows"]) == min(total, 500)
    for bad in (0, -1, 501):
        message = await error("list_booking_exceptions", {"limit": bad})
        assert "between 1 and 500" in message


@pytest.mark.anyio
async def test_list_booking_exceptions_rejects_an_undocumented_reason():
    message = await error("list_booking_exceptions", {"reason": "not_a_reason"})
    for reason in server.EXCEPTION_REASONS:
        assert reason in message


def test_documented_reasons_cover_every_reason_in_the_table(db):
    # Fails if the model gains a reason the server doesn't know about.
    in_table = {r[0] for r in db.execute("select distinct exception_reason from booking_exceptions").fetchall()}
    assert in_table <= server.EXCEPTION_REASONS


# --- resource ------------------------------------------------------------------

@pytest.mark.anyio
async def test_metric_definitions_resource_has_both_sections(db):
    async with Client(server.app) as client:
        result = await client.read_resource("docs://metric-definitions")
    text = result.contents[0].text
    assert "## What to build" in text
    assert "## Judgement calls and assumptions" in text
    # Each section stops at the next heading of the same level.
    assert "## The data" not in text
    assert "## Where the AI got it wrong" not in text
    for col in db.execute("select column_name from (describe clinic_daily_metrics)").fetchall():
        assert f"`{col[0]}`" in text


# --- read-only guarantees and connection handling ----------------------------

def test_a_write_through_the_server_connection_is_refused():
    with server.connect() as con:
        with pytest.raises(duckdb.Error, match="(?i)read.only"):
            con.execute("create table should_not_exist (x integer)")


def test_reading_the_raw_events_through_the_server_connection_is_refused():
    # The server must only see the marts, never the raw events, even though
    # DuckDB can normally read any CSV on disk.
    raw = ROOT / "data" / "booking_events.csv"
    assert raw.exists()
    with server.connect() as con:
        with pytest.raises(duckdb.PermissionException, match="disabled by configuration"):
            con.execute("select count(*) from read_csv(?)", [str(raw)]).fetchall()


def test_the_connection_is_closed_after_use():
    with server.connect() as con:
        con.execute("select 1")
    with pytest.raises(duckdb.ConnectionException):
        con.execute("select 1")


@pytest.mark.anyio
async def test_using_every_tool_leaves_the_warehouse_unchanged(db):
    clinic_id, first, last = db.execute(
        "select clinic_id, min(appointment_date), max(appointment_date) "
        "from clinic_daily_metrics group by 1 order by 1 limit 1"
    ).fetchone()
    before = sha256(server.WAREHOUSE)
    await ok("list_clinics")
    await ok("get_clinic_metrics", {"clinic_id": clinic_id, "start_date": iso(first), "end_date": iso(last)})
    await ok("list_booking_exceptions", {"limit": 500})
    async with Client(server.app) as client:
        await client.read_resource("docs://metric-definitions")
    assert sha256(server.WAREHOUSE) == before


@pytest.mark.anyio
async def test_missing_warehouse_gives_a_clear_error(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "WAREHOUSE", tmp_path / "missing.duckdb")
    message = await error("list_clinics")
    assert "python run.py" in message


@pytest.mark.anyio
async def test_locked_warehouse_gives_a_clear_error(tmp_path, monkeypatch):
    # Another process holding a write connection, as dbt does during a rebuild.
    locked = tmp_path / "locked.duckdb"
    holder = subprocess.Popen(
        [sys.executable, "-c",
         "import duckdb, sys; con = duckdb.connect(sys.argv[1]); "
         "print('ready', flush=True); sys.stdin.read()",
         str(locked)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
    )
    try:
        assert holder.stdout.readline().strip() == "ready"
        monkeypatch.setattr(server, "WAREHOUSE", locked)
        message = await error("list_clinics")
        assert "rebuilt" in message
    finally:
        holder.stdin.close()
        holder.wait(timeout=10)


# --- the real stdio process ----------------------------------------------------

@pytest.mark.anyio
async def test_server_runs_over_stdio_from_any_directory(tmp_path):
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(server.__file__).resolve())],
        cwd=tmp_path,
    )
    async with Client(params) as client:
        tools = (await client.list_tools()).tools
        result = await client.call_tool("list_clinics", {})
    assert len(tools) == 3
    assert not result.is_error
    assert result.structured_content["clinics"]
