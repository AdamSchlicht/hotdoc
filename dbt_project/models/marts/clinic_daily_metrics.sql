-- Stub so the project builds before you start. Replace it with your model.
-- Keep the model name, the grain (one row per clinic per appointment_date)
-- and these column names. Definitions are in README.md.
select
    cast(null as varchar) as clinic_id,
    cast(null as date)    as appointment_date,
    cast(null as integer) as total_bookings,
    cast(null as integer) as cancelled,
    cast(null as integer) as attended,
    cast(null as integer) as no_shows,
    cast(null as double)  as no_show_rate,
    cast(null as double)  as avg_lead_time_days
where false
