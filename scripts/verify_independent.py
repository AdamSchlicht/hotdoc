import csv, os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, available_timezones
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "output", "verify_independent.csv")

def ts(s):
    s = (s or "").strip()
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None  # unparseable counts as empty

LOW = datetime.min.replace(tzinfo=timezone.utc)
def nf(v):
    # None sorts before any real time, so the "latest" (last) is never unparseable
    return (v is not None, v or LOW)

# clinics -> tz (None when empty, invalid, or conflicting across duplicate rows)
# Names match the IANA list ignoring case and whitespace, and the list's spelling
# is used. The lookup goes through available_timezones(), not ZoneInfo() alone,
# so the behaviour doesn't depend on whether the filesystem is case-sensitive.
CANON = {n.lower(): n for n in available_timezones()}
names = defaultdict(set)
with open(os.path.join(ROOT, "data/clinics.csv"), newline="") as f:
    for r in csv.DictReader(f):
        if not (r["clinic_id"] or "").strip():
            continue  # blank clinic_id rows are dropped
        name = (r["timezone"] or "").strip()
        if name:
            # an invalid name stays as given, so it still conflicts with a valid copy
            names[r["clinic_id"]].add(CANON.get(name.lower(), name))
        else:
            names[r["clinic_id"]]
tzs = {c: ZoneInfo(next(iter(n))) if len(n) == 1 and next(iter(n)).lower() in CANON
       and CANON[next(iter(n)).lower()] == next(iter(n)) else None
       for c, n in names.items()}

# read events, dropping patient_id immediately
seen = {}
with open(os.path.join(ROOT, "data/booking_events.csv"), newline="") as f:
    for r in csv.DictReader(f):
        e = (r["booking_id"], r["event_type"].strip().lower(), ts(r["occurred_at"]),
             ts(r["appointment_start"]),
             ts(r["ingested_at"]), r["event_id"], r["clinic_id"])
        key = (e[0], e[1], e[2], e[3])
        rank = lambda x: (x[4] is None, x[4] or LOW, x[5])  # first ingested; unparseable last
        if key not in seen or rank(e) < rank(seen[key]):
            seen[key] = e

bk = defaultdict(list)
for e in seen.values():
    bk[e[0]].append(e)

agg = defaultdict(lambda: dict(t=0, c=0, a=0, n=0, lead=0.0, late=0))
for b, evs in bk.items():
    evs.sort(key=lambda e: (*nf(e[2]), *nf(e[4]), e[5]))
    appts = [e for e in evs if e[1] in ("booked", "rescheduled")]
    if not appts or appts[-1][3] is None:
        continue
    last = appts[-1]
    clinic = last[6]
    z = tzs.get(clinic)
    if z is None:
        continue
    date = last[3].astimezone(z).date().isoformat()
    booked = [e[2] for e in evs if e[1] == "booked" and e[2] is not None]
    known = [e[2] for e in evs if e[2] is not None]
    if not known:
        continue  # no first-made time: excluded
    first = min(booked) if booked else min(known)
    lead = (last[3] - first).total_seconds() / 86400
    outs = [e for e in evs if e[1] in ("cancelled", "arrived", "no_show")]
    g = agg[(clinic, date)]
    g["t"] += 1
    g["lead"] += lead
    if outs:
        o = outs[-1][1]
        g[{"cancelled": "c", "arrived": "a", "no_show": "n"}[o]] += 1
        # late: outcome is cancelled, and it came < 24h (elapsed UTC) before the final
        # appointment start, including at/after the start; exactly 24h is not late.
        # An unknown cancellation time means not late (last[3] is known here).
        if o == "cancelled" and outs[-1][2] is not None \
                and last[3] - outs[-1][2] < timedelta(hours=24):
            g["late"] += 1

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["clinic_id", "appointment_date", "total_bookings", "cancelled", "attended",
                "no_shows", "no_show_rate", "avg_lead_time_days", "late_cancellations"])
    for (c, d) in sorted(agg):
        g = agg[(c, d)]
        den = g["a"] + g["n"]
        rate = "" if den == 0 else round(g["n"] / den, 4)
        w.writerow([c, d, g["t"], g["c"], g["a"], g["n"], rate, round(g["lead"] / g["t"], 2), g["late"]])
print("rows", len(agg))
print({k: sum(g[k] for g in agg.values()) for k in ("t", "c", "a", "n", "late")})
