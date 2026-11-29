-- One row per real event in a booking's life.

with source as (
    select * from {{ source('raw', 'booking_events') }}
),

typed as (
    -- Cast explicitly so a different file can't change the types through CSV
    -- auto-detection. patient_id is dropped here so it can't reach any later model.
    select
        cast(event_id as varchar)                as event_id,
        cast(booking_id as varchar)              as booking_id,
        -- Blank means no clinic. Real IDs are kept exactly as they are.
        case
            when trim(cast(clinic_id as varchar)) <> '' then cast(clinic_id as varchar)
        end                                      as clinic_id,
        -- A variant spelling would otherwise drop out of every count.
        lower(trim(cast(event_type as varchar))) as event_type,
        -- try_cast: an unparseable timestamp becomes null instead of failing the
        -- build. warn_unparseable_timestamps counts them from the raw source.
        try_cast(occurred_at as timestamptz)       as occurred_at,
        try_cast(ingested_at as timestamptz)       as ingested_at,
        try_cast(appointment_start as timestamptz) as appointment_start
    from source
),

deduplicated as (
    -- The feed re-delivers events with a new event_id and ingested_at. Keep the
    -- copy that arrived first. partition by treats nulls as equal, so outcome
    -- events (which never have an appointment_start) collapse too.
    select *
    from typed
    qualify row_number() over (
        partition by booking_id, event_type, occurred_at, appointment_start
        order by ingested_at nulls last, event_id
    ) = 1
)

select * from deduplicated
