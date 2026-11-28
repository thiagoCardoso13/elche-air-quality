-- One row per episode above a threshold, using the rules in force on the day measured.
-- An episode above a limit value is not by itself a legal breach: limit values allow a
-- number of exceedances per calendar year.
with limits as (
    select
        *,
        coalesce(valid_from, date '1900-01-01') as from_date,
        coalesce(valid_to, date '9999-12-31') as to_date
    from {{ ref('limits') }}
),

-- Hourly rules: consecutive hours above the threshold form one episode.
hours_above as (
    select
        l.rule_id,
        h.sampling_point,
        h.station_id,
        h.pollutant,
        h.start_at,
        h.value_ugm3,
        h.start_at - row_number() over (
            partition by l.rule_id, h.sampling_point order by h.start_at
        ) * interval '1 hour' as episode
    from {{ ref('int_hourly') }} as h
    inner join limits as l
        on l.pollutant = h.pollutant
        and l.averaging = '1h'
        and h.local_date between l.from_date and l.to_date
    where h.value_ugm3 > l.threshold_ugm3
),

hourly_episodes as (
    select
        e.rule_id,
        e.sampling_point,
        e.station_id,
        e.pollutant,
        min(e.start_at) as started_at,
        max(e.start_at) + interval '1 hour' as ended_at,
        max(e.value_ugm3) as peak_ugm3
    from hours_above as e
    inner join limits as l using (rule_id)
    group by e.rule_id, e.sampling_point, e.station_id, e.pollutant, e.episode, l.consecutive_hours
    having count(*) >= l.consecutive_hours
),

-- Running 8-hour means (at least 6 values), dated by the day in which the window ends.
eight_hour as (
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
),

daily_values as (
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
),

daily_episodes as (
    select
        l.rule_id,
        d.sampling_point,
        d.station_id,
        d.pollutant,
        d.local_date::timestamp at time zone 'Europe/Madrid' as started_at,
        (d.local_date + 1)::timestamp at time zone 'Europe/Madrid' as ended_at,
        d.value_ugm3 as peak_ugm3
    from daily_values as d
    inner join limits as l
        on l.pollutant = d.pollutant
        and l.averaging = d.averaging
        and d.local_date between l.from_date and l.to_date
    where d.value_ugm3 > l.threshold_ugm3
),

episodes as (
    select * from hourly_episodes
    union all
    select * from daily_episodes
)

select
    e.*,
    l.kind,
    l.averaging,
    l.threshold_ugm3
from episodes as e
inner join limits as l using (rule_id)
