select * from {{ ref('stg_measurements') }} where value_ugm3 < 0
