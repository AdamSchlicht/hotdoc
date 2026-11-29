-- Bookings in the mart whose lead time is measured from their earliest known
-- event because they have no booked event. Their lead time is a lower bound,
-- so a high count here means avg_lead_time_days understates the real figure.
{{ config(severity = 'warn') }}

select booking_id, clinic_id
from {{ ref('booking_exceptions') }}
where exception_reason = 'approximated_lead_time'
