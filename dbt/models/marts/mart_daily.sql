-- Daily figures by local (Spanish) calendar day. A day has 23 or 25 hours when clocks change.
with daily as (
    select
        sampling_point,
        station_id,
        pollutant,
        local_date,
        count(value_ugm3) as valid_hours,
        avg(value_ugm3) as mean_ugm3,
        min(value_ugm3) as min_ugm3,
        max(value_ugm3) as max_ugm3
    from {{ ref('int_hourly') }}
    group by 1, 2, 3, 4
),

with_length as (
    select
        *,
        (extract(epoch from (
            ((local_date + 1)::timestamp at time zone 'Europe/Madrid')
            - (local_date::timestamp at time zone 'Europe/Madrid')
        )) / 3600)::integer as hours_in_day
    from daily
)

select
    *,
    -- 75 % data capture; check the official rule before quoting daily means as compliance.
    valid_hours >= 0.75 * hours_in_day as is_complete
from with_length
