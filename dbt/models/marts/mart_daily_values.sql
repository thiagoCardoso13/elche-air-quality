-- The daily figure each guideline is compared with, per series and Spanish local day:
-- the 24-hour mean, and the highest running 8-hour mean.
with eight_hour as (
    -- Windows need at least 6 values and are dated by the day in which they end.
    select
        sampling_point,
        station_id,
        pollutant,
        local_date,
        case
            when count(value_ugm3) over w >= 6 then avg(value_ugm3) over w
        end as mean_8h
    from {{ ref('int_hourly') }}
    window w as (
        partition by sampling_point order by start_at rows between 7 preceding and current row
    )
)

select sampling_point, station_id, pollutant, local_date, '24h' as averaging,
    mean_ugm3 as value_ugm3
from {{ ref('mart_daily') }}
where is_complete

union all

select sampling_point, station_id, pollutant, local_date, '8h_max' as averaging,
    max(mean_8h) as value_ugm3
from eight_hour
group by sampling_point, station_id, pollutant, local_date
having count(mean_8h) >= 18
