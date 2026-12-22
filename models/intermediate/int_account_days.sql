-- One row per account and posting day. The bank's posting ids do not give the order of postings within a day
-- (interest is posted before the month-end fee but has a higher id), so the ledger is reconciled per day:
-- the balance the bank recorded at the end of the day should equal everything posted to date.
with days as (
    select
        account_id,
        posted_on,
        count(*) as postings,
        sum(signed_amount_czk) as net_posted_czk,
        sum(case when purpose = 'interest' then 1 else 0 end) as interest_postings,
        sum(case when purpose = 'statement fee' then 1 else 0 end) as fee_postings
    from {{ ref('stg_transactions') }}
    group by 1, 2
),

expected as (
    select
        *,
        sum(net_posted_czk) over (
            partition by account_id order by posted_on rows between unbounded preceding and current row
        ) as expected_closing_czk
    from days
),

-- Of the balances recorded that day, the one nearest the expected closing is the day's closing balance.
nearest as (
    select
        e.account_id,
        e.posted_on,
        t.balance_after_czk,
        row_number() over (
            partition by e.account_id, e.posted_on
            order by abs(t.balance_after_czk - e.expected_closing_czk), t.transaction_id
        ) as rank_nearest
    from expected as e
    inner join {{ ref('stg_transactions') }} as t
        on e.account_id = t.account_id and e.posted_on = t.posted_on
)

select
    e.account_id,
    e.posted_on,
    e.postings,
    e.net_posted_czk,
    e.interest_postings,
    e.fee_postings,
    e.expected_closing_czk,
    n.balance_after_czk as recorded_closing_czk,
    n.balance_after_czk - e.expected_closing_czk as drift_czk
from expected as e
inner join nearest as n
    on e.account_id = n.account_id and e.posted_on = n.posted_on and n.rank_nearest = 1
