# Notes

## How I approached it


## Judgement calls and assumptions

The full profiling is in `docs/profiling.md`. These rules, together with the column definitions in README.md, are the spec the model and the tests are built from.

- **Re-delivered events.** The feed sometimes sends an event twice. The copies have different `event_id` and `ingested_at` values but are otherwise identical. Events with the same `booking_id`, `event_type`, `occurred_at` and `appointment_start` count as one event, and I keep the copy ingested first. `appointment_start` is always empty on outcome events, so two empty values count as a match. (This dataset has 166 such pairs, including 58 `arrived`, 11 `cancelled` and 4 `no_show`.)
- **Event order.** Events are ordered by `occurred_at`, the time the thing actually happened. Ties are broken by `ingested_at`, then `event_id`. I don't order by `ingested_at` because some events arrive days or weeks late, and that would let an old reschedule override a newer one. (484 bookings here would end up on a different appointment.)
- **Which date a booking lands on.** A booking's appointment is the `appointment_start` on its latest `booked` or `rescheduled` event. That UTC time is converted to the clinic's IANA timezone, and the local calendar date is `appointment_date`. Using the IANA zone handles daylight saving: Melbourne and Adelaide leave DST inside the date range.
- **Bookings with no outcome.** Not every booking has a final `cancelled`, `arrived` or `no_show` event yet. These still count in `total_bookings` but in none of the three outcome columns, so `cancelled + attended + no_shows` can be less than `total_bookings`.
- **Outcome.** A booking's outcome is its latest `cancelled`, `arrived` or `no_show` event. This dataset never has more than one per booking, but the rule decides if another dataset does.
- **Late cancellations.** A booking cancelled at or after its appointment start still counts as `cancelled`, not as a no-show. (171 here, up to 3 hours after the start.) See the open question below.
- **Unknown timezones.** A booking needs its clinic's timezone to get a local date. If the timezone is unknown, the booking is left out of the mart. Unknown covers four cases: a blank `clinic_id`, a `clinic_id` that isn't in clinics.csv, a clinic with an empty timezone, and a timezone that isn't a valid IANA name (checked exactly, so case matters). All four are treated the same way. (One clinic here, `C999`, with 48 bookings, isn't in clinics.csv.)
- **Duplicate clinics.** If a `clinic_id` appears more than once in clinics.csv, it counts as one clinic, so its bookings aren't double-counted. If the copies disagree on timezone, it's treated as an unknown timezone and its bookings are excluded, because there's no way to know which is right. Timezones are compared after trimming whitespace, and an empty timezone on one copy doesn't count as a disagreement: the copy that has one is used. A warn-level test on the raw file reports duplicate `clinic_id`s.
- **No appointment time.** A booking with no `booked` and no `rescheduled` event, or whose latest one has an empty `appointment_start`, has no appointment time. It can't be placed on a date, so it's left out of the mart.
- **Booking exceptions.** Every booking the mart leaves out or approximates goes into a separate `booking_exceptions` table: one row per booking, with booking ID, clinic ID, a reason and whether it's excluded from the mart. The reasons, checked in this order, are `no_appointment_time` (excluded), `unknown_timezone` (excluded) and `approximated_lead_time` (kept). Warn-level tests report the excluded and approximated rows. The table holds no patient identifiers.
- **No `booked` event.** A booking that has reschedules but no `booked` event still counts, and its date comes from its latest reschedule. There's no real "first made" time, so its lead time is measured from its earliest known event instead. That's a lower bound: the booking was made at or before then. It's flagged `approximated_lead_time` in `booking_exceptions`. I chose this over leaving the average blank because `check_output.py` is the contract downstream users rely on, and it requires `avg_lead_time_days` to be a number.
- **Clinic changes within a booking.** The booking belongs to the clinic on the event that sets its final appointment, since that's where the appointment happens. If that event has a blank `clinic_id`, the booking has no clinic: it doesn't borrow one from another event. A booking with no appointment event at all uses the clinic on its latest event, which only matters for `booking_exceptions`.
- **Event type.** `event_type` is compared in lower case without surrounding whitespace, so a variant spelling in another dataset isn't dropped from every count.
- **Lead time.** `avg_lead_time_days` is the time from when the booking was first made to its final appointment start, as elapsed time in fractional days: seconds / 86,400. "First made" is the `occurred_at` of its earliest `booked` event (or its earliest known event if it has none, see above). It's measured on the UTC timestamps, so a daylight-saving change between booking and appointment doesn't add or remove an hour. The average is over every booking on that clinic and date, including cancelled and unresolved ones.
- **No-show rate.** `no_shows / (attended + no_shows)`, left blank when both are 0. Cancelled bookings aren't part of it.
- **Rounding.** `no_show_rate` to 4 decimal places, `avg_lead_time_days` to 2.
- **Defending against other datasets.** The grading dataset is different, so staging casts every column explicitly instead of relying on CSV type detection. Warn-level tests report lifecycle quirks this dataset doesn't have: missing or multiple `booked` events, more than one outcome, events after the outcome, and a `clinic_id` that changes within a booking. The rules above decide how these are handled. The tests make them visible in the build without failing it.

### Open questions for the product team

- **Late cancellations.** Should a cancellation made at or after the appointment start count as a cancellation or as a no-show? I've counted it as `cancelled`, as the event says. If product treats very late cancellations as no-shows, that changes both `cancelled` and `no_show_rate`.


## Where the AI got it wrong, and how I caught it


## How I checked the numbers


## What I'd do with another hour

