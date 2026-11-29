-- Bookings left out of the mart (unknown timezone or no appointment time).
-- A warning, not a failure: they're expected in a real feed, but someone
-- should see how many there are. Details are in booking_exceptions.
{{ config(severity = 'warn') }}

select booking_id, clinic_id, exception_reason
from {{ ref('booking_exceptions') }}
where is_excluded
