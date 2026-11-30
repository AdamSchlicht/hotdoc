-- One row per clinic_id.

with source as (
    select * from {{ source('raw', 'clinics') }}
),

valid_timezones as (
    -- No two names on the list differ only by case, so matching on lower() is unambiguous.
    select name as timezone, lower(name) as timezone_key from pg_timezone_names()
),

typed as (
    select
        cast(source.clinic_id as varchar)   as clinic_id,
        cast(source.clinic_name as varchar) as clinic_name,
        cast(source.city as varchar)        as city,
        cast(source.state as varchar)       as state,
        -- An empty timezone means the same as a missing one.
        nullif(trim(cast(source.timezone as varchar)), '') as timezone_as_given,
        -- The list's spelling, so "australia/perth" works as Australia/Perth.
        -- Null when the name isn't on the list.
        valid_timezones.timezone as timezone
    from source
    left join valid_timezones
        on valid_timezones.timezone_key = lower(trim(cast(source.timezone as varchar)))
    -- A row with no clinic_id can't match any booking.
    where trim(cast(source.clinic_id as varchar)) <> ''
),

deduplicated as (
    -- A clinic listed twice would double-count its bookings through the join.
    -- If its copies disagree on timezone there's no way to know which is right,
    -- so it gets none. Copies are compared on the corrected name, or on the name
    -- as given when it isn't on the list, so an invalid copy still counts as a
    -- disagreement. count(distinct) ignores nulls, so an empty copy doesn't.
    -- The descriptive columns aren't used downstream; min() just picks one consistently.
    select
        clinic_id,
        min(clinic_name) as clinic_name,
        min(city)        as city,
        min(state)       as state,
        case
            when count(distinct coalesce(timezone, timezone_as_given)) = 1 then max(timezone)
        end as timezone
    from typed
    group by clinic_id
)

select * from deduplicated
