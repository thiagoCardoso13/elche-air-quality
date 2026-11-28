-- Fails if mart_daily has more than one row per sampling_point, local_date.
select sampling_point, local_date
from {{ ref('mart_daily') }}
group by sampling_point, local_date
having count(*) > 1
