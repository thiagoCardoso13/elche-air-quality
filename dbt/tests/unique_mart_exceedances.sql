-- Fails if an episode appears twice.
select rule_id, sampling_point, started_at
from {{ ref('mart_exceedances') }}
group by rule_id, sampling_point, started_at
having count(*) > 1
