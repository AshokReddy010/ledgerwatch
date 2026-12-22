-- The PKDD'99 documentation publishes the loan outcomes: 203 A, 31 B, 403 C, 45 D. A load or decode that changes
-- them is wrong, whatever else passes.
with expected as (
    select 'A' as status_code, 203 as loans union all
    select 'B', 31 union all
    select 'C', 403 union all
    select 'D', 45
),

actual as (
    select status_code, count(*) as loans from {{ ref('stg_loans') }} group by 1
)

select e.status_code, e.loans as expected, a.loans as actual
from expected as e
left join actual as a on e.status_code = a.status_code
where a.loans is null or a.loans <> e.loans
