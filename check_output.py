#!/usr/bin/env python3
"""Check that output/clinic_daily_metrics.csv has the right shape.

This checks the contract (columns, grain, types), not whether the numbers
are right. Checking the numbers is up to you.
"""
import csv
import sys
from datetime import date
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent / "output" / "clinic_daily_metrics.csv"
COLUMNS = ["clinic_id", "appointment_date", "total_bookings", "cancelled", "attended",
           "no_shows", "no_show_rate", "avg_lead_time_days", "late_cancellations"]
INT_COLUMNS = ["total_bookings", "cancelled", "attended", "no_shows", "late_cancellations"]


def main() -> int:
    problems = []

    def check(ok: bool, message: str) -> bool:
        print(("  ok    " if ok else "  FAIL  ") + message)
        if not ok:
            problems.append(message)
        return ok

    if not check(OUTPUT.exists(), f"{OUTPUT.name} exists (run `python run.py` first)"):
        return 1

    with open(OUTPUT, newline="") as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames or []
        rows = list(reader)

    check(header == COLUMNS, f"columns are {', '.join(COLUMNS)}" +
          ("" if header == COLUMNS else f" (found: {', '.join(header)})"))
    check(not any("patient" in h.lower() for h in header), "no patient identifiers in the output")
    if not check(len(rows) > 0, "output has rows (the starting stub produces none)"):
        return 1
    if header != COLUMNS:
        return 1

    keys = [(r["clinic_id"], r["appointment_date"]) for r in rows]
    check(len(keys) == len(set(keys)), "one row per clinic per appointment_date")

    bad_dates = [r["appointment_date"] for r in rows if not _is_date(r["appointment_date"])]
    check(not bad_dates, "appointment_date is YYYY-MM-DD" + (f" (e.g. {bad_dates[0]!r})" if bad_dates else ""))

    bad_ints = [(c, r[c]) for r in rows for c in INT_COLUMNS if not _is_int(r[c])]
    check(not bad_ints, "count columns are whole numbers" + (f" (e.g. {bad_ints[0]})" if bad_ints else ""))

    if not bad_ints:
        over = [r for r in rows
                if int(float(r["cancelled"])) + int(float(r["attended"])) + int(float(r["no_shows"]))
                > int(float(r["total_bookings"]))]
        check(not over, "cancelled + attended + no_shows <= total_bookings")
        late_over = [r for r in rows
                     if int(float(r["late_cancellations"])) > int(float(r["cancelled"]))]
        check(not late_over, "late_cancellations <= cancelled")

    bad_rates = [r["no_show_rate"] for r in rows if r["no_show_rate"] not in ("", None)
                 and not (_is_float(r["no_show_rate"]) and 0 <= float(r["no_show_rate"]) <= 1)]
    check(not bad_rates, "no_show_rate is blank or between 0 and 1")

    bad_lead = [r["avg_lead_time_days"] for r in rows if not _is_float(r["avg_lead_time_days"])]
    check(not bad_lead, "avg_lead_time_days is a number")

    dates = sorted(r["appointment_date"] for r in rows if _is_date(r["appointment_date"]))
    print(f"\n  {len(rows)} rows, {len({k[0] for k in keys})} clinics, "
          f"appointment dates {dates[0]} to {dates[-1]}" if dates else "")

    if problems:
        print(f"\n{len(problems)} problem(s) found.")
        return 1
    print("\nShape looks right. That doesn't mean the numbers are, so check those yourself.")
    return 0


def _is_date(s: str) -> bool:
    try:
        date.fromisoformat(s)
        return len(s) == 10
    except (TypeError, ValueError):
        return False


def _is_float(s: str) -> bool:
    try:
        float(s)
        return True
    except (TypeError, ValueError):
        return False


def _is_int(s: str) -> bool:
    return _is_float(s) and float(s) == int(float(s))


if __name__ == "__main__":
    sys.exit(main())
