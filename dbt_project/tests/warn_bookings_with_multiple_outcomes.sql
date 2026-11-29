-- A booking should end with one outcome. When there are several, the latest
-- by occurred_at wins, so the counts depend on that rule.
{{ config(severity = 'warn') }}

select booking_id, count(*) as outcome_events
from {{ ref('stg_booking_events') }}
where event_type in ('cancelled', 'arrived', 'no_show')
group by booking_id
having count(*) > 1
