-- Fails if stg_measurements has more than one row per sampling_point, start_at.
select sampling_point, start_at
from {{ ref('stg_measurements') }}
group by sampling_point, start_at
having count(*) > 1
