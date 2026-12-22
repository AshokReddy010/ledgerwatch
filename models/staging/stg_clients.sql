-- The birth number is YYMMDD with 50 added to the month for women: decode it into a date and a gender here,
-- so no model downstream ever handles the raw identifier.
with parsed as (
    select
        cast(client_id as integer) as client_id,
        cast(district_id as integer) as district_id,
        cast(substr(birth_number, 1, 2) as integer) as yy,
        cast(substr(birth_number, 3, 2) as integer) as mm_raw,
        cast(substr(birth_number, 5, 2) as integer) as dd
    from {{ source('bank', 'client') }}
)

select
    client_id,
    district_id,
    {{ make_date('1900 + yy', 'case when mm_raw > 50 then mm_raw - 50 else mm_raw end', 'dd') }} as birth_date,
    case when mm_raw > 50 then 'F' else 'M' end as gender
from parsed
