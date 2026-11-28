-- Valid measurements only, with readable station and pollutant.
select
    m.sampling_point,
    split_part(m.sampling_point, '_', 2) as station_id,
    p.pollutant,
    m.start_at,
    m.value::double precision as value_ugm3,
    m.verification = 1 as is_verified
from {{ source('raw', 'measurements') }} as m
inner join {{ ref('pollutants') }} as p using (pollutant_code)
where m.validity > 0
  and m.value is not null
  and m.unit = 'ug.m-3'
