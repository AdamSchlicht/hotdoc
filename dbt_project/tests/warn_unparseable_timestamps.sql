-- Raw events with a non-empty timestamp that didn't parse. Staging treats
-- these as empty so the build doesn't fail, but each one may move a booking's
-- date, outcome or lead time, so make them visible. Reads the raw source,
-- because staging has already turned them into nulls.
{{ config(severity = 'warn') }}

select event_id, booking_id
from {{ source('raw', 'booking_events') }}
where (trim(occurred_at) <> '' and try_cast(occurred_at as timestamptz) is null)
    or (trim(ingested_at) <> '' and try_cast(ingested_at as timestamptz) is null)
    or (trim(appointment_start) <> '' and try_cast(appointment_start as timestamptz) is null)
