-- Fails if a series has two figures of one kind for a day.
select sampling_point, local_date, averaging
from {{ ref('mart_daily_values') }}
group by sampling_point, local_date, averaging
having count(*) > 1
