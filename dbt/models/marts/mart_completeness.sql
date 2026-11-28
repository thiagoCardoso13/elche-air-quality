-- Share of published hours with a valid value, per sampling point and local month.
select
    sampling_point,
    station_id,
    pollutant,
    date_trunc('month', local_date)::date as month,
    count(*) as hours,
    count(*) filter (where is_valid) as valid_hours,
    round(100.0 * count(*) filter (where is_valid) / count(*), 1) as valid_pct
from {{ ref('int_hourly') }}
group by 1, 2, 3, 4
