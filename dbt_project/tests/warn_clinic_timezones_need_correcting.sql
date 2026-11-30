-- clinics.csv rows whose timezone matches an IANA name only after ignoring case
-- or surrounding whitespace. stg_clinics corrects these, so the numbers are
-- right, but the source should be fixed. Reads the raw source, because staging
-- has already corrected them.
{{ config(severity = 'warn') }}

select
    clinics.clinic_id,
    clinics.timezone   as timezone_in_source,
    zones.name         as corrected_timezone
from {{ source('raw', 'clinics') }} as clinics
inner join pg_timezone_names() as zones
    on lower(trim(clinics.timezone)) = lower(zones.name)
where clinics.timezone <> zones.name
