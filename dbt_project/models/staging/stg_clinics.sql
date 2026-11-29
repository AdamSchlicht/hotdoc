-- One row per clinic_id.

with source as (
    select * from {{ source('raw', 'clinics') }}
),

typed as (
    select
        cast(clinic_id as varchar)   as clinic_id,
        cast(clinic_name as varchar) as clinic_name,
        cast(city as varchar)        as city,
        cast(state as varchar)       as state,
        -- An empty timezone means the same as a missing one.
        nullif(trim(cast(timezone as varchar)), '') as timezone
    from source
    -- A row with no clinic_id can't match any booking.
    where trim(cast(clinic_id as varchar)) <> ''
),

deduplicated as (
    -- A clinic listed twice would double-count its bookings through the join.
    -- If its copies disagree on timezone there's no way to know which is right,
    -- so it gets none. count(distinct) ignores nulls, so an empty copy isn't a
    -- disagreement. The descriptive columns aren't used downstream; min() just
    -- picks one consistently.
    select
        clinic_id,
        min(clinic_name) as clinic_name,
        min(city)        as city,
        min(state)       as state,
        case when count(distinct timezone) = 1 then min(timezone) end as timezone
    from typed
    group by clinic_id
)

select * from deduplicated
