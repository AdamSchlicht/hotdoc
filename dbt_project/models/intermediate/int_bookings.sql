-- One row per booking, with the exclusion reason set for bookings the mart
-- can't use. The rules are in "Judgement calls" in NOTES.md.

with events as (
    select * from {{ ref('stg_booking_events') }}
),

clinics as (
    select * from {{ ref('stg_clinics') }}
),

valid_timezones as (
    -- An invalid name makes DuckDB's timezone conversion fail the whole build,
    -- so a name must be on this list before it's used.
    select name as timezone from pg_timezone_names()
),

-- Every "latest" below uses the same order: occurred_at, then ingested_at, then
-- event_id. Ordering by ingested_at first would let a late-arriving old event win.
-- Nulls (unparseable times) sort last, so they never beat a real time.
final_appointment as (
    select booking_id, clinic_id, appointment_start as appointment_start_at
    from events
    where event_type in ('booked', 'rescheduled')
    qualify row_number() over (
        partition by booking_id
        order by occurred_at desc nulls last, ingested_at desc nulls last, event_id desc
    ) = 1
),

final_outcome as (
    select booking_id, event_type as outcome, occurred_at as outcome_at
    from events
    where event_type in ('cancelled', 'arrived', 'no_show')
    qualify row_number() over (
        partition by booking_id
        order by occurred_at desc nulls last, ingested_at desc nulls last, event_id desc
    ) = 1
),

latest_event as (
    -- Only used for the clinic of a booking with no appointment event.
    select booking_id, clinic_id
    from events
    qualify row_number() over (
        partition by booking_id
        order by occurred_at desc nulls last, ingested_at desc nulls last, event_id desc
    ) = 1
),

first_made as (
    -- With no booked event that has a usable time, the earliest known event is a
    -- lower bound on when the booking was made. min() skips unparseable (null) times.
    select
        booking_id,
        coalesce(
            min(occurred_at) filter (where event_type = 'booked'),
            min(occurred_at)
        ) as first_made_at,
        count(occurred_at) filter (where event_type = 'booked') = 0 as has_no_booked_time
    from events
    group by booking_id
),

bookings as (
    select
        first_made.booking_id,
        -- The appointment happens at the clinic that set its final time. Only a
        -- booking with no appointment event falls back to its latest event, so a
        -- blank clinic isn't replaced by another event's clinic.
        case
            when final_appointment.booking_id is not null then final_appointment.clinic_id
            else latest_event.clinic_id
        end as clinic_id,
        final_appointment.appointment_start_at,
        first_made.first_made_at,
        first_made.has_no_booked_time,
        final_outcome.outcome,
        final_outcome.outcome_at
    from first_made
    left join final_appointment on final_appointment.booking_id = first_made.booking_id
    left join final_outcome on final_outcome.booking_id = first_made.booking_id
    left join latest_event on latest_event.booking_id = first_made.booking_id
),

with_timezone as (
    select
        bookings.*,
        valid_timezones.timezone
    from bookings
    left join clinics on clinics.clinic_id = bookings.clinic_id
    left join valid_timezones on valid_timezones.timezone = clinics.timezone
)

select
    booking_id,
    clinic_id,
    appointment_start_at,
    cast(timezone(timezone, appointment_start_at) as date) as appointment_date,
    first_made_at,
    outcome,
    outcome_at,
    -- Elapsed time on the UTC timestamps, so a DST change doesn't add or remove an hour.
    (epoch(appointment_start_at) - epoch(first_made_at)) / 86400.0 as lead_time_days,
    -- Under 24h of notice, including after the start, measured in elapsed UTC time
    -- like lead time. An unknown time gives null, which coalesce counts as not late.
    coalesce(
        outcome = 'cancelled'
            and epoch(appointment_start_at) - epoch(outcome_at) < 86400,
        false
    ) as is_late_cancellation,
    has_no_booked_time
        and appointment_start_at is not null
        and first_made_at is not null as is_lead_time_approximated,
    case
        when appointment_start_at is null then 'no_appointment_time'
        when timezone is null then 'unknown_timezone'
        -- A null lead time could leave a day's average blank, which check_output.py rejects.
        when first_made_at is null then 'no_first_made_time'
    end as exclusion_reason
from with_timezone
