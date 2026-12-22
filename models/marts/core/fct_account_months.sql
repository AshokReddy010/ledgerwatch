-- One row per account and month with activity: turnover, cash, and the month's closing balance.
with days as (
    select
        account_id,
        {{ month_start('posted_on') }} as month,
        posted_on,
        recorded_closing_czk
    from {{ ref('int_account_days') }}
),

closing as (
    select account_id, month, recorded_closing_czk as closing_balance_czk
    from days
    qualify row_number() over (partition by account_id, month order by posted_on desc) = 1
),

lows as (
    select account_id, month, min(recorded_closing_czk) as lowest_daily_balance_czk,
        sum(case when recorded_closing_czk < 0 then 1 else 0 end) as days_closed_negative
    from days
    group by 1, 2
),

flows as (
    select
        account_id,
        posted_month as month,
        sum(case when direction = 'credit' and is_customer_initiated then amount_czk else 0 end) as credits_czk,
        sum(case when direction = 'debit' and is_customer_initiated then amount_czk else 0 end) as debits_czk,
        sum(case when channel = 'cash deposit' then amount_czk else 0 end) as cash_in_czk,
        sum(case when channel in ('cash withdrawal', 'card withdrawal') and is_customer_initiated
                 then amount_czk else 0 end) as cash_out_czk,
        sum(case when channel = 'cash deposit' then 1 else 0 end) as cash_deposits,
        sum(case when purpose = 'pension' then amount_czk else 0 end) as pension_czk,
        sum(case when purpose = 'penalty interest' then 1 else 0 end) as penalty_interest_postings,
        count(*) as postings
    from {{ ref('fct_transactions') }}
    group by 1, 2
)

select
    f.account_id,
    f.month,
    f.postings,
    f.credits_czk,
    f.debits_czk,
    f.cash_in_czk,
    f.cash_out_czk,
    f.cash_deposits,
    f.pension_czk,
    f.penalty_interest_postings,
    c.closing_balance_czk,
    lw.lowest_daily_balance_czk,
    lw.days_closed_negative
from flows as f
inner join closing as c on f.account_id = c.account_id and f.month = c.month
inner join lows as lw on f.account_id = lw.account_id and f.month = lw.month
