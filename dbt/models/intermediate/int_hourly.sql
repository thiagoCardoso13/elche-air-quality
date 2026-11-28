-- One row per sampling point and hour between its first and last published hour,
-- so that gaps and invalid hours are visible.
with sampling_points as (
    select
        m.sampling_point,
        split_part(m.sampling_point, '_', 2) as station_id,
        p.pollutant,
        min(m.start_at) as first_at,
        max(m.start_at) as last_at
    from {{ source('raw', 'measurements') }} as m
    inner join {{ ref('pollutants') }} as p using (pollutant_code)
    group by 1, 2, 3
),

hours as (
    select
        sampling_point,
        station_id,
        pollutant,
        generate_series(first_at, last_at, interval '1 hour') as start_at
    from sampling_points
)

select
    h.sampling_point,
    h.station_id,
    h.pollutant,
    h.start_at,
    (h.start_at at time zone 'Europe/Madrid')::date as local_date,
    s.value_ugm3,
    s.sampling_point is not null as is_valid
from hours as h
left join {{ ref('stg_measurements') }} as s
    on s.sampling_point = h.sampling_point and s.start_at = h.start_at
