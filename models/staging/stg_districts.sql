-- Column meanings from the bank's data description (A1 to A16). A12 and A15 hold '?' where unknown.
select
    cast(a1 as integer) as district_id,
    a2 as district_name,
    a3 as region,
    cast(a4 as integer) as inhabitants,
    cast(a9 as integer) as cities,
    cast(a10 as decimal(5, 1)) / 100 as urban_share,
    cast(a11 as integer) as average_salary_czk,
    cast(nullif(a12, '?') as decimal(5, 2)) / 100 as unemployment_rate_1995,
    cast(a13 as decimal(5, 2)) / 100 as unemployment_rate_1996,
    cast(a14 as integer) as entrepreneurs_per_1000,
    cast(nullif(a15, '?') as integer) as crimes_1995,
    cast(a16 as integer) as crimes_1996
from {{ source('bank', 'district') }}
