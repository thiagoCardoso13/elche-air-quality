-- An hourly rule without consecutive_hours would never match.
select * from {{ ref('limits') }} where averaging = '1h' and consecutive_hours is null
