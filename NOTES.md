# Notes

## How I approached it

I ran it as a small version of a spec, test, build, verify loop, with me making the decisions and the agent doing the work. I used Claude Code with Opus 5.5 at high effort for the main session, because the task is mostly judgement, and sonnet for the independent check, so a different model reviewed the work.

**Setup** 

- `CLAUDE.md` with working rules: profile before modelling, give me options and let me decide, write tests first, never weaken a test to make it pass, nothing hard-coded to this dataset, and no patient identifiers.
- Two reusable skills. `profile-source` checks raw data against its data dictionary and reports without fixing. `verify-metrics` recomputes the output independently and diffs it.
- A stop hook, so the agent can't finish a turn while the build, the dbt tests or `check_output.py` fail.

**The loop**

1. **Plan.** The agent summarised the task and listed ambiguities, with no code. I corrected one misreading, then left the ambiguities open until I had data.
2. **Profile.** `/profile-source` wrote `docs/profiling.md`. The data was mostly clean, with four real problems: re-delivered events, late-arriving events, an unknown clinic, and timezones with a daylight-saving change inside the range.
3. **Decide.** For each issue the agent gave options and a recommendation. I made the calls, and they're recorded below with the number of bookings each affects.
4. **Tests first.** The agent wrote dbt unit tests for each decision. I checked every expected value by hand before anything ran. dbt-duckdb can't build a normal fixture from a CSV-backed source, which the agent confirmed in a scratch copy first, so the staging tests use SQL fixtures that pass timestamps as plain strings, the way the raw CSV holds them.
5. **Build.** In layers: staging cleans and types the raw data, `int_bookings` rebuilds one row per booking, and the mart aggregates. Excluded or approximated bookings go to `booking_exceptions` with a reason, so nothing disappears silently.
6. **Verify.** An independent recalculation, a check that the comparison catches deliberate errors, and my own hand trace (see below).

**Where I overrode the agent.**

- **Blank lead times.** It recommended leaving `avg_lead_time_days` null if every booking on a clinic date had no booked event. That would fail `check_output.py` on a dataset with this case, and small clinics often have one or two bookings a day. I chose a documented lower bound (the earliest known event), flagged in `booking_exceptions`, because the output contract is what downstream users rely on.
- **Unknown clinics.** Its first rule only covered a clinic missing from `clinics.csv`. I extended it to blank and invalid timezones.
- **Error-level tests on input data.** These became warnings, with the model handling the case. The one error-level test left on input, `not_null` on `stg_clinics.clinic_id`, now guards the model's own filter: staging drops blank IDs first, so input data can't fail it.

**The hook changed during the session.** It first fired during planning, before my first commit. The agent recognised the failure as expected and didn't write code to get past it as I specified in `CLAUDE.md`. I changed the hook to run only when build files change. Later the agent found another gap. Committing red tests meant nothing was uncommitted, so the hook skipped a broken build. The hook now records the last green run and checks whenever the code moves past it.

## Columns added after the brief

README.md is the original brief and stays unchanged. These columns come after it, in this order, and are part of the spec in the same way.

| Column | Definition |
| --- | --- |
| `late_cancellations` | How many of the `cancelled` bookings were cancelled less than 24 hours before their appointment start, including at or after the start. See "Late cancellations" below. |

`check_output.py` expects these columns too, and checks that `late_cancellations` is a whole number no greater than `cancelled`.

## Judgement calls and assumptions

The full profiling is in `docs/profiling.md`. These rules, together with the column definitions in README.md and in "Columns added after the brief" above, are the spec the model and the tests are built from.

- **Re-delivered events.** The feed sometimes sends an event twice. The copies have different `event_id` and `ingested_at` values but are otherwise identical. Events with the same `booking_id`, `event_type`, `occurred_at` and `appointment_start` count as one event, and I keep the copy ingested first. `appointment_start` is always empty on outcome events, so two empty values count as a match. (This dataset has 166 such pairs, including 58 `arrived`, 11 `cancelled` and 4 `no_show`.)
- **Event order.** Events are ordered by `occurred_at`, the time the thing actually happened. Ties are broken by `ingested_at`, then `event_id`. I don't order by `ingested_at` because some events arrive days or weeks late, and that would let an old reschedule override a newer one. (484 bookings here would end up on a different appointment.) An unparseable time sorts last, so an event whose `occurred_at` doesn't parse can't beat one that does. If it's the only candidate, for example a booking's only `booked` event, it's still used.
- **Which date a booking lands on.** A booking's appointment is the `appointment_start` on its latest `booked` or `rescheduled` event. That UTC time is converted to the clinic's IANA timezone, and the local calendar date is `appointment_date`. Using the IANA zone handles daylight saving: Melbourne and Adelaide leave DST inside the date range.
- **Bookings with no outcome.** Not every booking has a final `cancelled`, `arrived` or `no_show` event yet. These still count in `total_bookings` but in none of the three outcome columns, so `cancelled + attended + no_shows` can be less than `total_bookings`.
- **Outcome.** A booking's outcome is its latest `cancelled`, `arrived` or `no_show` event. This dataset never has more than one per booking, but the rule decides if another dataset does.
- **Cancellations after the start.** A booking cancelled at or after its appointment start still counts as `cancelled`, not as a no-show. (171 here, up to 3 hours after the start.) It also counts as a late cancellation. See the open question below.
- **Late cancellations.** A cancelled booking is late if its cancellation came less than 24 hours before its appointment start. That includes cancellations at or after the start. The start is the final one, the same one that sets `appointment_date`, so a booking rescheduled to a sooner time is judged against the new time. The cancellation time is the `occurred_at` of the booking's outcome event, and only a booking whose outcome is `cancelled` can be late. The 24 hours is elapsed time on the UTC timestamps, like lead time, so a daylight-saving change doesn't move the line. Exactly 24 hours before is not late. If the cancellation time or the appointment start is unknown, the booking isn't counted as late, and a warn-level test reports it. (898 of the 2,109 cancellations in the raw data had less than 24 hours' notice, 171 of them at or after the start, before C999's exclusion.)
- **Unknown timezones.** A booking needs its clinic's timezone to get a local date. If the timezone is unknown, the booking is left out of the mart. Unknown covers four cases: a blank `clinic_id`, a `clinic_id` that isn't in clinics.csv, a clinic with an empty timezone, and a timezone that doesn't match a name in DuckDB's IANA timezone list. All four are treated the same way. (One clinic here, `C999`, with 48 bookings, isn't in clinics.csv.)
- **Timezone spelling.** A clinic's timezone is matched against DuckDB's IANA list ignoring case and surrounding whitespace, and the correctly cased name from the list is used. So ` australia/perth ` becomes `Australia/Perth`. No two names on the list differ only by case, so the match is never ambiguous. A warn-level test reports clinics whose timezone needed correcting, so the source data can be fixed. DuckDB's list also includes 40 legacy three-letter aliases, such as `AET`. These are accepted as they are. Python's tz database doesn't have them, so the verify scripts would treat such a clinic as unknown and disagree with the model. None of the current data uses one.
- **Duplicate clinics.** If a `clinic_id` appears more than once in clinics.csv, it counts as one clinic, so its bookings aren't double-counted. If the copies disagree on timezone, it's treated as an unknown timezone and its bookings are excluded, because there's no way to know which is right. Timezones are compared after correcting their spelling (see above), so `australia/perth` and `Australia/Perth` agree. A name that isn't on the list does count as a disagreement with a valid one. An empty timezone on one copy doesn't: the copy that has one is used. A warn-level test on the raw file reports duplicate `clinic_id`s.
- **Blank clinic IDs in clinics.csv.** A clinics.csv row with a blank `clinic_id` can't be matched to any booking, so it's dropped. A warn-level test on the raw file reports such rows.
- **Unparseable timestamps.** A timestamp that can't be parsed is treated as empty, so one bad value doesn't fail the build. The raw CSV is read as text and staging does the parsing, because CSV type detection only samples the file and would otherwise fail on a bad value it didn't sample. A warn-level test counts raw rows with a non-empty timestamp that didn't parse. An unparseable `appointment_start` on the latest appointment event means no appointment time, with no fallback to an earlier start (see below).
- **No appointment time.** A booking with no `booked` and no `rescheduled` event, or whose latest one has an empty `appointment_start`, has no appointment time. It can't be placed on a date, so it's left out of the mart.
- **Booking exceptions.** Every booking the mart leaves out or approximates goes into a separate `booking_exceptions` table: one row per booking, with booking ID, clinic ID, a reason and whether it's excluded from the mart. The reasons, checked in this order, are `no_appointment_time` (excluded), `unknown_timezone` (excluded), `no_first_made_time` (excluded) and `approximated_lead_time` (kept). Warn-level tests report the excluded and approximated rows. The table holds no patient identifiers.
- **No usable `booked` event.** A booking that has reschedules but no `booked` event still counts, and its date comes from its latest reschedule. The same applies when its `booked` event's `occurred_at` doesn't parse. There's no real "first made" time, so its lead time is measured from its earliest event with a parseable `occurred_at` instead. That's a lower bound: the booking was made at or before then. It's flagged `approximated_lead_time` in `booking_exceptions`. I chose this over leaving the average blank because `check_output.py` is the contract downstream users rely on, and it requires `avg_lead_time_days` to be a number.
- **No first-made time at all.** If none of a booking's events has a parseable `occurred_at`, there's no first-made time and no lead time. It's left out of the mart with reason `no_first_made_time`, because a null lead time could leave `avg_lead_time_days` blank and break `check_output.py`.
- **Clinic changes within a booking.** The booking belongs to the clinic on the event that sets its final appointment, since that's where the appointment happens. If that event has a blank `clinic_id`, the booking has no clinic: it doesn't borrow one from another event. A booking with no appointment event at all uses the clinic on its latest event, which only matters for `booking_exceptions`.
- **Event type.** `event_type` is compared in lower case without surrounding whitespace, so a variant spelling in another dataset isn't dropped from every count.
- **Lead time.** `avg_lead_time_days` is the time from when the booking was first made to its final appointment start, as elapsed time in fractional days: seconds / 86,400. "First made" is the `occurred_at` of its earliest `booked` event, or of its earliest event with a parseable `occurred_at` if no `booked` event has one (see above). It's measured on the UTC timestamps, so a daylight-saving change between booking and appointment doesn't add or remove an hour. The average is over every booking on that clinic and date, including cancelled and unresolved ones.
- **No-show rate.** `no_shows / (attended + no_shows)`, left blank when both are 0. Cancelled bookings aren't part of it.
- **Rounding.** `no_show_rate` to 4 decimal places, `avg_lead_time_days` to 2.
- **Defending against other datasets.** The grading dataset is different, so staging casts every column explicitly instead of relying on CSV type detection. Warn-level tests report lifecycle quirks this dataset doesn't have: missing or multiple `booked` events, more than one outcome, events after the outcome, and a `clinic_id` that changes within a booking. The rules above decide how these are handled. The tests make them visible in the build without failing it.

### Open questions for the product team

- **Cancellations after the start.** Should a cancellation made at or after the appointment start count as a cancellation or as a no-show? I've counted it as `cancelled`, as the event says. If product treats very late cancellations as no-shows, that changes both `cancelled` and `no_show_rate`.

## Where the AI got it wrong, and how I caught it

1. **It assumed every booking has an outcome.** Its kickoff summary described bookings as split into cancelled, attended and no-show. The README only requires the three to add up to no more than the total. I caught it reviewing the summary.
2. **Its unknown clinic rule was too narrow, and the gap would have crashed the build.** The first rule and test only covered a clinic missing from `clinics.csv`. I asked for blank and invalid timezones too. The agent confirmed that an invalid IANA name makes DuckDB fail the whole build, so a single typo in another dataset's `clinics.csv` would have broken `run.py`. The model now checks names against DuckDB's timezone list first.
3. **It added error-level tests on input data without being asked.** A `unique` / `not_null` test on clinics at error level would fail `run.py` on any dataset with a duplicate or blank clinic row. Input-data tests are now warnings, and the model handles the case. The tests that can fail the build are the unit tests, the output contract tests, and a `not_null` on `stg_clinics` that only checks the model's own filter.
4. **Its first verification wasn't independent.** The session that wrote the model also wrote the checker, so a misreading of the spec could be in both. The agent flagged this itself. I had a fresh Sonnet agent, given only README.md, NOTES.md and the raw data, write a new check without seeing the models.
5. **The independent agent made its own mistakes, caught by the main agent.** It described excluded bookings as silently dropped, though they're in `booking_exceptions`. And its timezone check depended on the operating system: it ignored case on macOS but not on Linux. (Its script also wrote output to a session scratchpad path, but that was the main agent's prompt, not the independent agent's mistake. The main agent moved it to `output/`.)
6. **The tooling had a gap.** The agent proposed, and I approved, a change to the stop hook so it skipped whenever nothing was uncommitted. Committing red tests then meant a broken build went unchecked. The agent spotted its own gap, and the hook now tracks the last green run.

## How I checked the numbers

- **Unit tests for every rule.** I checked each expected value by hand before running anything.
- **An independent recalculation.** A fresh Sonnet agent wrote `scripts/verify_independent.py` in plain Python working only from the README, these notes and the raw data. It matches the dbt output on all 536 rows, in every column. The main agent later updated it for the robustness and timezone-spelling rules.
- **Checking that the check works.** I broke the checker on purpose to make sure the comparison catches real errors:
  - ordering by `ingested_at` gives 409 of 536 rows wrong
  - using UTC dates gives 336 wrong, plus 62 clinic-dates that shouldn't exist
  - skipping de-duplication changes nothing, because every metric is worked out once per booking (earliest booked event, latest reschedule, latest outcome), and an exact copy can't change those. De-duplication still matters for the data-quality tests, and for anything that counts events.
- **Tracing bookings by hand.** I traced three of the bookings from their raw events to `int_bookings` and all three matched.
- **Exceptions.** 48 bookings are excluded, all at C999 (unknown clinic). None have an approximated lead time or no appointment time in this dataset.
- **A clean clone.** A fresh clone with a new Python 3.12 virtual environment, installed from requirements.txt, runs run.py and check_output.py cleanly. All 5 models build, all 23 unit tests pass, and 14 of the 15 data tests pass. The 15th is a warning: the 48 excluded C999 bookings. The output is 536 rows across 12 clinics, byte-identical to my working copy.

## What I'd do with another hour

I'd spend it fixing problems at the source rather than adding more code here:

- **Fix the feed upstream.** Take the specific findings to the team that owns ingestion: 166 re-delivered events, and events arriving up to 35 days late. Get C999 added to the clinic reference data so its 48 bookings flow through. Get product's answer on late cancellations.
- **Add a data contract on the event feed,** so duplicates, unknown event types and unknown clinics are caught where they arrive, not in every downstream model.
- **Run the same checks in CI.** The stop hook becomes a GitHub Actions job running the build, the tests and the independent check on every pull request, whether a person or an agent raised it.
- **Monitor it in production.** Alert when the exception count, duplicate rate or late-arrival lag jumps, and add a freshness check on `ingested_at`.
- **Make the model incremental** once volume justifies it, with a reprocessing window wide enough for late events. 35 days is the longest seen here.
- **Agree the timezone rules across engines,** so the SQL and the Python checks can't disagree on unusual names. DuckDB's list has 40 legacy three-letter aliases, such as `AET`, that Python's tz database doesn't.
