#!/usr/bin/env python3
"""Build the pipeline and write output/clinic_daily_metrics.csv.

This is the one command we run when we assess your submission, on a machine
set to UTC, against a different dataset with the same shape. Change anything
you like, as long as `python run.py` still reads from data/ and writes that file.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT / "dbt_project"
WAREHOUSE = PROJECT / "warehouse.duckdb"
OUTPUT = ROOT / "output" / "clinic_daily_metrics.csv"


def main() -> int:
    os.environ["TZ"] = "UTC"
    if hasattr(time, "tzset"):
        time.tzset()

    # Start from a clean warehouse every time, like a fresh clone would.
    for f in PROJECT.glob("warehouse.duckdb*"):
        f.unlink()

    build = subprocess.run(
        [sys.executable, "-m", "dbt.cli.main", "build",
         "--project-dir", str(PROJECT), "--profiles-dir", str(PROJECT)],
        cwd=PROJECT,
    )
    if build.returncode != 0:
        print("\ndbt build failed. See the log above.", file=sys.stderr)
        return 1

    import duckdb

    OUTPUT.parent.mkdir(exist_ok=True)
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    con.sql(
        "copy (select * from clinic_daily_metrics order by clinic_id, appointment_date) "
        f"to '{OUTPUT.as_posix()}' (header, delimiter ',')"
    )
    rows = con.sql("select count(*) from clinic_daily_metrics").fetchall()[0][0]
    con.close()
    print(f"\nWrote {rows} rows to {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
