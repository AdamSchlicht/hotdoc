-- Cancelled bookings in the mart whose cancellation time didn't parse. Without
-- it there's no way to tell how much notice the clinic got, so they aren't
-- counted as late, and late_cancellations may undercount by this many.
{{ config(severity = 'warn') }}

select booking_id, clinic_id
from {{ ref('int_bookings') }}
where exclusion_reason is null
    and outcome = 'cancelled'
    and outcome_at is null
