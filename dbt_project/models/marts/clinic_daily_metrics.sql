-- One row per clinic per local appointment date. Definitions are in README.md,
-- and the judgement calls are in NOTES.md.

with bookings as (
    select * from {{ ref('int_bookings') }}
    -- Excluded bookings have no usable date. They're listed in booking_exceptions.
    where exclusion_reason is null
),

daily as (
    select
        clinic_id,
        appointment_date,
        count(*)                                     as total_bookings,
        count(*) filter (where outcome = 'cancelled') as cancelled,
        count(*) filter (where outcome = 'arrived')   as attended,
        count(*) filter (where outcome = 'no_show')   as no_shows,
        avg(lead_time_days)                          as avg_lead_time_days,
        count(*) filter (where is_late_cancellation) as late_cancellations
    from bookings
    group by clinic_id, appointment_date
)

select
    clinic_id,
    appointment_date,
    cast(total_bookings as integer) as total_bookings,
    cast(cancelled as integer)      as cancelled,
    cast(attended as integer)       as attended,
    cast(no_shows as integer)       as no_shows,
    -- nullif leaves the rate blank on 0 / 0 rather than failing or showing 0.
    round(no_shows / nullif(attended + no_shows, 0), 4) as no_show_rate,
    round(avg_lead_time_days, 2)                       as avg_lead_time_days,
    -- Last, after the README's columns. Defined in NOTES.md.
    cast(late_cancellations as integer)                as late_cancellations
from daily
