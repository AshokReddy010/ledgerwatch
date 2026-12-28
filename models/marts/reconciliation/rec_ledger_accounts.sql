-- Slim CI check: a comment-only change, to show which nodes Slim CI selects.
-- One row per account: where its ledger stands at the end of the data and how the drift built up.
with daily as (
    select * from {{ ref('rec_ledger_daily') }}
),

last_day as (
    select account_id, drift_czk as final_drift_czk, recorded_closing_czk as final_balance_czk
    from daily
    qualify row_number() over (partition by account_id order by posted_on desc) = 1
)

select
    d.account_id,
    l.final_balance_czk,
    l.final_drift_czk,
    count(*) as posting_days,
    sum(case when d.status = 'matched' then 1 else 0 end) as matched_days,
    sum(case when d.status = 'rounding difference' then 1 else 0 end) as rounding_days,
    sum(case when d.status = 'break' then 1 else 0 end) as break_days,
    sum(case when d.drift_change_czk <> 0 then 1 else 0 end) as drift_events,
    sum(case when d.drift_cause = 'interest posting rounded' then 1 else 0 end) as drift_events_on_interest_days,
    max(abs(d.drift_czk)) as max_abs_drift_czk,
    min(case when d.drift_change_czk <> 0 then d.posted_on end) as first_drift_on,
    case
        when max(abs(d.drift_czk)) = 0 then 'reconciled'
        when max(abs(d.drift_czk)) <= {{ var('rounding_tolerance_czk') }} then 'rounding only'
        else 'needs investigation'
    end as status
from daily as d
inner join last_day as l on d.account_id = l.account_id
group by d.account_id, l.final_balance_czk, l.final_drift_czk
