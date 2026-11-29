#!/usr/bin/env python3
"""Recompute clinic_daily_metrics from the raw CSVs, independently of dbt.

Written from the spec alone (README.md column definitions and the "Judgement
calls" in NOTES.md), in plain Python, so a mistake in the dbt SQL or in DuckDB
can't be repeated here. Writes output/verify_metrics.csv, then compares it with
output/clinic_daily_metrics.csv if that exists. Prints only counts and IDs,
never patient identifiers.
"""
import csv
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import available_timezones, ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "output" / "verify_metrics.csv"
DBT_OUT = ROOT / "output" / "clinic_daily_metrics.csv"
COLUMNS = ["clinic_id", "appointment_date", "total_bookings", "cancelled", "attended",
           "no_shows", "no_show_rate", "avg_lead_time_days"]
OUTCOMES = {"cancelled", "arrived", "no_show"}
APPOINTMENT_EVENTS = {"booked", "rescheduled"}


def ts(value):
    value = (value or "").strip()
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def load_events():
    with open(DATA / "booking_events.csv", newline="") as f:
        for row in csv.DictReader(f):
            # patient_id is never read.
            yield {
                "event_id": row["event_id"],
                "booking_id": row["booking_id"],
                "clinic_id": row["clinic_id"],
                "event_type": row["event_type"].strip().lower(),
                "occurred_at": ts(row["occurred_at"]),
                "ingested_at": ts(row["ingested_at"]),
                "appointment_start": ts(row["appointment_start"]),
            }


def dedupe(events):
    # Same booking, type, occurred_at and appointment_start = one event.
    # None == None in Python, so empty appointment_starts match each other.
    kept = {}
    for e in events:
        key = (e["booking_id"], e["event_type"], e["occurred_at"], e["appointment_start"])
        rank = (e["ingested_at"], e["event_id"])
        if key not in kept or rank < (kept[key]["ingested_at"], kept[key]["event_id"]):
            kept[key] = e
    return list(kept.values())


def order(e):
    return (e["occurred_at"], e["ingested_at"], e["event_id"])


def load_timezones():
    # A clinic listed more than once is one clinic. Copies that disagree on
    # (non-empty) timezone leave it unknown.
    valid = available_timezones()
    names = defaultdict(set)
    with open(DATA / "clinics.csv", newline="") as f:
        for row in csv.DictReader(f):
            name = (row["timezone"] or "").strip()
            names[row["clinic_id"]].update([name] if name else [])
    return {
        clinic: ZoneInfo(next(iter(n))) if len(n) == 1 and next(iter(n)) in valid else None
        for clinic, n in names.items()
    }


def compute():
    zones = load_timezones()
    by_booking = defaultdict(list)
    for e in dedupe(load_events()):
        by_booking[e["booking_id"]].append(e)

    days = defaultdict(lambda: {"total": 0, "cancelled": 0, "arrived": 0, "no_show": 0, "leads": []})
    excluded = defaultdict(int)
    approximated = 0
    for booking_id, events in by_booking.items():
        events.sort(key=order)
        appt_events = [e for e in events if e["event_type"] in APPOINTMENT_EVENTS]
        outcomes = [e for e in events if e["event_type"] in OUTCOMES]
        final = appt_events[-1] if appt_events else None
        start = final["appointment_start"] if final else None
        clinic = final["clinic_id"] if final else events[-1]["clinic_id"]
        if start is None:
            excluded["no_appointment_time"] += 1
            continue
        zone = zones.get(clinic)
        if zone is None:
            excluded["unknown_timezone"] += 1
            continue
        booked = [e for e in events if e["event_type"] == "booked"]
        first_made = booked[0]["occurred_at"] if booked else events[0]["occurred_at"]
        approximated += not booked

        day = days[(clinic, start.astimezone(zone).date().isoformat())]
        day["total"] += 1
        if outcomes:
            day[outcomes[-1]["event_type"]] += 1
        # Aware datetimes subtract as absolute elapsed time, so DST can't shift it.
        day["leads"].append((start - first_made).total_seconds() / 86400)

    rows = []
    for (clinic, date), d in sorted(days.items()):
        seen = d["arrived"] + d["no_show"]
        rows.append({
            "clinic_id": clinic, "appointment_date": date, "total_bookings": d["total"],
            "cancelled": d["cancelled"], "attended": d["arrived"], "no_shows": d["no_show"],
            "no_show_rate": "" if seen == 0 else round(d["no_show"] / seen, 6),
            "avg_lead_time_days": round(sum(d["leads"]) / len(d["leads"]), 6),
        })
    print(f"bookings: {len(by_booking)}, excluded: {dict(excluded)}, approximated lead time: {approximated}")
    return rows


def compare(ours):
    with open(DBT_OUT, newline="") as f:
        theirs = {(r["clinic_id"], r["appointment_date"]): r for r in csv.DictReader(f)}
    ours = {(r["clinic_id"], r["appointment_date"]): {k: str(v) for k, v in r.items()} for r in ours}
    only_ours, only_theirs = sorted(ours.keys() - theirs.keys()), sorted(theirs.keys() - ours.keys())
    tolerance = {"no_show_rate": 0.0001, "avg_lead_time_days": 0.01}
    mismatches = []
    for key in sorted(ours.keys() & theirs.keys()):
        for col in COLUMNS[2:]:
            a, b = ours[key][col], theirs[key][col]
            if (a == "") != (b == ""):
                mismatches.append((key, col, a, b))
            elif a == "":
                continue
            elif col in tolerance:
                # A tiny epsilon so rounding to the stated places isn't itself a mismatch.
                if abs(float(a) - float(b)) > tolerance[col] + 1e-9:
                    mismatches.append((key, col, a, b))
            elif int(float(a)) != int(float(b)):
                mismatches.append((key, col, a, b))
    bad_keys = {m[0] for m in mismatches}
    print(f"rows: verify {len(ours)}, dbt {len(theirs)}; only in verify {len(only_ours)}, only in dbt {len(only_theirs)}")
    print(f"matching rows: {len(ours.keys() & theirs.keys()) - len(bad_keys)}, mismatched rows: {len(bad_keys)}")
    for key in only_ours[:10]:
        print("  only in verify:", key)
    for key in only_theirs[:10]:
        print("  only in dbt:", key)
    for m in mismatches[:50]:
        print("  mismatch:", m)
    return not (only_ours or only_theirs or mismatches)


def main():
    rows = compute()
    OUT.parent.mkdir(exist_ok=True)
    with open(OUT, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows)} rows to {OUT.relative_to(ROOT)}")
    if not DBT_OUT.exists():
        print("no dbt output to compare with; run python run.py first")
        return 1
    return 0 if compare(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
