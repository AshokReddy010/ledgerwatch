-- Daily ledger reconciliation: recorded closing balance against the sum of postings, per account and day.
with days as (
    select
        *,
        drift_czk - coalesce(lag(drift_czk) over (partition by account_id order by posted_on), 0)
            as drift_change_czk
    from {{ ref('int_account_days') }}
)

select
    account_id,
    posted_on,
    postings,
    net_posted_czk,
    expected_closing_czk,
    recorded_closing_czk,
    drift_czk,
    drift_change_czk,
    interest_postings > 0 as is_interest_day,
    case
        when drift_czk = 0 then 'matched'
        when abs(drift_czk) <= {{ var('rounding_tolerance_czk') }} then 'rounding difference'
        else 'break'
    end as status,
    case
        when drift_change_czk = 0 then null
        when interest_postings > 0 then 'interest posting rounded'
        when abs(drift_change_czk) <= {{ var('rounding_tolerance_czk') }} then 'unexplained rounding'
        else 'unexplained'
    end as drift_cause
from days
