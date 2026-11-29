-- Bookings the mart leaves out or approximates, so none of them disappear
-- without a trace. An exclusion outranks an approximation.

with bookings as (
    select * from {{ ref('int_bookings') }}
)

select
    booking_id,
    clinic_id,
    coalesce(exclusion_reason, 'approximated_lead_time') as exception_reason,
    exclusion_reason is not null as is_excluded,
    appointment_start_at,
    lead_time_days
from bookings
where exclusion_reason is not null
    or is_lead_time_approximated
