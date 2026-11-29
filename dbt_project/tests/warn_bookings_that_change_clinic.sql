-- A booking should stay with one clinic. When it moves, it's counted at the
-- clinic on the event that sets its final appointment.
{{ config(severity = 'warn') }}

select booking_id, count(distinct clinic_id) as clinics
from {{ ref('stg_booking_events') }}
group by booking_id
having count(distinct clinic_id) > 1
