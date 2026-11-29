-- The lifecycle says every booking starts with exactly one booked event.
-- The model copes with none (no lead time) or several (the earliest counts),
-- but either one means the feed is off, so make it visible.
{{ config(severity = 'warn') }}

select booking_id, count(*) filter (where event_type = 'booked') as booked_events
from {{ ref('stg_booking_events') }}
group by booking_id
having count(*) filter (where event_type = 'booked') <> 1
