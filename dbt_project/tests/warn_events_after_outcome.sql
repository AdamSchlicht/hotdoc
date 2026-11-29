-- Nothing should happen to a booking after its outcome. A reschedule after a
-- cancellation, for example, still moves the appointment date under the current
-- rules, which may not be what really happened.
{{ config(severity = 'warn') }}

with first_outcome as (
    select booking_id, min(occurred_at) as outcome_at
    from {{ ref('stg_booking_events') }}
    where event_type in ('cancelled', 'arrived', 'no_show')
    group by booking_id
)

select e.booking_id, count(*) as events_after_outcome
from {{ ref('stg_booking_events') }} as e
inner join first_outcome as o
    on e.booking_id = o.booking_id
    and e.occurred_at > o.outcome_at
group by e.booking_id
