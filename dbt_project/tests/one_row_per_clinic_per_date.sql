select clinic_id, appointment_date, count(*) as n
from {{ ref('clinic_daily_metrics') }}
group by clinic_id, appointment_date
having count(*) > 1
