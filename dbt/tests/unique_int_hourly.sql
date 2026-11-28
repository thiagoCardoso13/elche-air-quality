-- Fails if int_hourly has more than one row per sampling_point, start_at.
select sampling_point, start_at
from {{ ref('int_hourly') }}
group by sampling_point, start_at
having count(*) > 1
