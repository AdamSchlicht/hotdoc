# Source profiling

I profiled the raw CSVs in `data/` directly with DuckDB, not through the dbt models, on 2026-11-29.
The lifecycle checks run after removing the near-duplicates described in row 4, so that each pattern is counted once.

## Findings

| Area | Dictionary says | Data shows | Count | Example IDs |
|---|---|---|---|---|
| clinics: shape | One row per clinic; `clinic_id`, `clinic_name`, `city`, `state`, `timezone` | 12 rows, all VARCHAR, no nulls, `clinic_id` unique. 4 IANA zones: Melbourne, Adelaide, Brisbane, Perth (3 clinics each) | 12 | C001–C012 |
| booking_events: shape | 8 columns | 37,098 rows, 16,273 distinct bookings. Auto-detect reads the three timestamps as TIMESTAMPTZ and the rest as VARCHAR, which matches the dictionary. This relies on `auto_detect`; one bad value in a new dataset would turn a column into text | 37,098 | – |
| booking_events: `event_id` | Unique | Unique: no duplicate IDs and no exact duplicate rows | 0 | – |
| booking_events: near-duplicates | One event per thing that happened | Events that are identical apart from `event_id` and `ingested_at` (same booking, type, `occurred_at`, `appointment_start`, clinic and patient). They look like re-deliveries, 2 min to 6 h apart by `ingested_at`. Split: 84 booked, 58 arrived, 11 cancelled, 9 rescheduled, 4 no_show. If not removed, outcomes and booked events are double-counted | 166 groups (332 rows) | bk_632a21fd027b30fe, bk_ab812573d4c4bd3f, bk_29c194a7043845f9 |
| `event_type` values | booked, rescheduled, cancelled, arrived, no_show | Exactly those 5. No case or whitespace variants | 5 | – |
| `patient_id` nulls | Set only on `booked` | Set on all 16,357 booked events and null on all others | 0 violations | – |
| `appointment_start` nulls | Set on `booked` and `rescheduled` only | Set on all of those and null on all others | 0 violations | – |
| Timestamp formats | ISO 8601 UTC with `Z` | One format everywhere (`YYYY-MM-DDTHH:MM:SSZ`), all parse. `appointment_start` is always on a 15-minute boundary | 0 bad | – |
| Timestamp ranges | – | `occurred_at` 2026-02-01 → 2026-04-26; `ingested_at` 2026-02-01 → 2026-04-27; `appointment_start` 2026-03-01T21:15Z → 2026-04-26T13:45Z (local 2 Mar → 26 Apr) | – | – |
| `ingested_at` vs `occurred_at` | – | Never ingested before it occurred. 96% are ingested within 1 h, but 252 events arrive 7+ days late (max 35 days). Late events are only `booked` (854 ≥ 1 day) and `rescheduled` (266 ≥ 1 day) | 1,120 ≥ 1 day late | – |
| Event order: `occurred_at` vs `ingested_at` | – | Sorting a booking's events by `ingested_at` gives a different order from `occurred_at` | 1,342 bookings | bk_00cdeb932e84ef7b, bk_14b2e656e8cc512b, bk_1716a3934d1420bc |
| Final appointment depends on order | "On a rescheduled event it's the new time" | The latest `appointment_start` by `occurred_at` differs from the latest by `ingested_at` (late-arriving reschedules). No ties in `occurred_at` within a booking | 484 bookings | bk_0a3efbd3807fafef, bk_3b66e06febf7032d, bk_46a93aa98d0cde81 |
| Relationship: events → clinics | Every booking is with a clinic | `C999` appears in events but not in clinics.csv, so it has no timezone | 1 clinic, 48 bookings, 105 events | bk_3a50f85773118a48, bk_c1c31aed656e99be, bk_03386f728a2f5040 |
| Relationship: clinics → events | – | Every clinic in clinics.csv has events | 0 | – |
| Lifecycle: start event | Exactly one `booked` | Every booking has exactly one (after removing near-duplicates). No event occurs before its `booked` event | 0 violations | – |
| Lifecycle: end event | Ends with one of cancelled / arrived / no_show | 16,075 have exactly one end event. No conflicting or repeated end events and no events after the end | 0 violations | – |
| Lifecycle: no end event | – | No outcome. All 198 have a final start more than 2 days before the data ends, so they're unresolved rather than in the future. (Already decided: count in total only.) | 198 | bk_0137a385493557cb, bk_034c7d488426c0b7, bk_042741fdac8d2b53 |
| Lifecycle: constant values | `clinic_id` belongs to the booking | `clinic_id` never changes within a booking | 0 | – |
| Reschedules | Any number | 0: 13,042 · 1: 2,158 · 2: 793 · 3: 280. None reschedules to the same time. 2,941 bookings move to a different local date | 3,231 rescheduled | bk_033b18610e5df254, bk_05ae770b84a63ce2, bk_064f121d9317b89f |
| Local date vs UTC date | Output date is the clinic's calendar date | The final start's local date differs from its UTC date. Local times run up to 23:30 at the after-hours clinics | 2,539 bookings | bk_07aadb7fb6eb3fe2, bk_0a8f3f60be0e314f, bk_0c8857afb118c240 |
| Daylight saving | IANA zone | Melbourne and Adelaide leave DST on 5 Apr 2026, inside the data range. A fixed summer offset would give the wrong date for 75 bookings (39 Melbourne, 36 Adelaide). Brisbane and Perth have no DST | 75 | – |
| Outcome timing | – | `arrived`: −20 min to +10 min from the start. `no_show`: always 15 min to 2 h after the start. `cancelled`: up to 30 days before, but 171 are cancelled at or after the start (up to 3 h after) | 171 late cancellations | – |
| Lead time (first `booked` → final start) | – | Always positive: 0.03 to 47.1 days, median 4.7 days. 102 bookings are under 1 h | 0 negative | – |

## Decisions needed

1. **Near-duplicate events (166 groups).** Remove them, and choose the key to deduplicate on: booking, type, `occurred_at` and `appointment_start`, or something narrower.
2. **Event ordering.** Should "latest reschedule" mean latest by `occurred_at` or by `ingested_at`? It changes the final appointment for 484 bookings. And how should ties be broken?
3. **Unknown clinic `C999` (48 bookings).** It has no timezone, so there's no local date. Exclude it (and flag it), fall back to UTC, or something else?
4. **Late cancellations (171).** Bookings cancelled at or after the start: still count them as `cancelled`?
5. **Lead-time units.** Fractional days (elapsed time / 24 h), or whole calendar days in the clinic's timezone?
6. **Lead-time end point.** Measure to the final start, or the originally booked start? 3,231 bookings were rescheduled.
7. **Lead-time population.** Average over all bookings on the date, including cancelled and unresolved ones, or only some of them?
8. **Defending against quirks this dataset doesn't have.** The grading dataset may contain things this one doesn't: several or missing `booked` events, conflicting end events, events after the end, changing `clinic_id`, unparseable timestamps. Should I add rules and warn-level tests for these now, or handle only what's here?
