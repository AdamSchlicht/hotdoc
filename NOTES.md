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
- **Unknown clinics.** Bookings with a `clinic_id` that isn't in clinics.csv have no timezone, so they have no local date. They're left out of the mart, and a warn-level test reports them in the build. (One clinic here, `C999`, with 48 bookings.)
- **Lead time.** `avg_lead_time_days` is the time from the booking's first `booked` event (`occurred_at`) to its final appointment start, as elapsed time in fractional days: seconds / 86,400. It's measured on the UTC timestamps, so a daylight-saving change between booking and appointment doesn't add or remove an hour. If a booking has more than one `booked` event, the earliest counts. The average is over every booking on that clinic and date, including cancelled and unresolved ones.
- **No-show rate.** `no_shows / (attended + no_shows)`, left blank when both are 0. Cancelled bookings aren't part of it.
- **Rounding.** `no_show_rate` to 4 decimal places, `avg_lead_time_days` to 2.
- **Defending against other datasets.** The grading dataset is different, so staging casts every column explicitly instead of relying on CSV type detection. Warn-level tests report lifecycle quirks this dataset doesn't have: missing or multiple `booked` events, conflicting outcomes, events after the outcome, and a `clinic_id` that changes within a booking. They show up in the build without failing it.

### Open questions for the product team

- **Late cancellations.** Should a cancellation made at or after the appointment start count as a cancellation or as a no-show? I've counted it as `cancelled`, as the event says. If product treats very late cancellations as no-shows, that changes both `cancelled` and `no_show_rate`.


## Where the AI got it wrong, and how I caught it


## How I checked the numbers


## What I'd do with another hour

