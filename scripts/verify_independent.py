import csv, os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, available_timezones
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "output", "verify_independent.csv")

def ts(s):
    s = s.strip()
    if not s:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)

# clinics -> tz (None when empty, invalid, or conflicting across duplicate rows)
# Names are checked against available_timezones() because ZoneInfo() alone is
# case-insensitive on some filesystems, and NOTES.md says the check is exact.
VALID = available_timezones()
names = defaultdict(set)
with open(os.path.join(ROOT, "data/clinics.csv"), newline="") as f:
    for r in csv.DictReader(f):
        name = (r["timezone"] or "").strip()
        if name:
            names[r["clinic_id"]].add(name)
        else:
            names[r["clinic_id"]]
tzs = {c: ZoneInfo(next(iter(n))) if len(n) == 1 and next(iter(n)) in VALID else None
       for c, n in names.items()}

# read events, dropping patient_id immediately
seen = {}
with open(os.path.join(ROOT, "data/booking_events.csv"), newline="") as f:
    for r in csv.DictReader(f):
        e = (r["booking_id"], r["event_type"].strip().lower(), ts(r["occurred_at"]),
             ts(r["appointment_start"]) if r["appointment_start"].strip() else None,
             ts(r["ingested_at"]), r["event_id"], r["clinic_id"])
        key = (e[0], e[1], e[2], e[3])
        if key not in seen or (e[4], e[5]) < (seen[key][4], seen[key][5]):
            seen[key] = e

bk = defaultdict(list)
for e in seen.values():
    bk[e[0]].append(e)

agg = defaultdict(lambda: dict(t=0, c=0, a=0, n=0, lead=0.0))
for b, evs in bk.items():
    evs.sort(key=lambda e: (e[2], e[4], e[5]))
    appts = [e for e in evs if e[1] in ("booked", "rescheduled")]
    if not appts or appts[-1][3] is None:
        continue
    last = appts[-1]
    clinic = last[6]
    z = tzs.get(clinic)
    if z is None:
        continue
    date = last[3].astimezone(z).date().isoformat()
    booked = [e for e in evs if e[1] == "booked"]
    first = booked[0] if booked else evs[0]
    lead = (last[3] - first[2]).total_seconds() / 86400
    outs = [e for e in evs if e[1] in ("cancelled", "arrived", "no_show")]
    g = agg[(clinic, date)]
    g["t"] += 1
    g["lead"] += lead
    if outs:
        o = outs[-1][1]
        g[{"cancelled": "c", "arrived": "a", "no_show": "n"}[o]] += 1

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["clinic_id", "appointment_date", "total_bookings", "cancelled", "attended",
                "no_shows", "no_show_rate", "avg_lead_time_days"])
    for (c, d) in sorted(agg):
        g = agg[(c, d)]
        den = g["a"] + g["n"]
        rate = "" if den == 0 else round(g["n"] / den, 4)
        w.writerow([c, d, g["t"], g["c"], g["a"], g["n"], rate, round(g["lead"] / g["t"], 2)])
print("rows", len(agg))
