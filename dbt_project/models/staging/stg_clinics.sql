-- One row per clinic.

with source as (
    select * from {{ source('raw', 'clinics') }}
)

select
    cast(clinic_id as varchar)   as clinic_id,
    cast(clinic_name as varchar) as clinic_name,
    cast(city as varchar)        as city,
    cast(state as varchar)       as state,
    -- An empty timezone means the same as a missing one.
    nullif(trim(cast(timezone as varchar)), '') as timezone
from source
