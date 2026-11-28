-- Fails if mart_completeness has more than one row per sampling_point, month.
select sampling_point, month
from {{ ref('mart_completeness') }}
group by sampling_point, month
having count(*) > 1
