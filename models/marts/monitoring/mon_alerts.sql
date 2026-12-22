{{ config(post_hook=["{{ ledgerwatch.restrict_by_region() }}"]) }}
-- Transaction monitoring: four scenarios, one alert table. Thresholds are dbt vars (dbt_project.yml) so they can be
-- tuned and the effect measured (mon_threshold_tuning). An alert is a lead for an analyst, not a finding.
{% set m = var('monitoring') %}

with tx as (
    select * from {{ ref('fct_transactions') }}
),

-- 1. Structuring: repeated cash deposits just under the reporting threshold within a short window.
near_threshold as (
    select account_id, posted_on, amount_czk, transaction_id
    from tx
    where channel = 'cash deposit'
      and amount_czk >= {{ m.cash_threshold_czk * m.structuring_floor_share }}
      and amount_czk < {{ m.cash_threshold_czk }}
),

structuring_windows as (
    select
        a.account_id,
        a.posted_on,
        count(*) as deposits,
        sum(b.amount_czk) as total_czk
    from near_threshold as a
    inner join near_threshold as b
        on a.account_id = b.account_id
        and b.posted_on between {{ dbt.dateadd('day', -(m.structuring_window_days - 1), 'a.posted_on') }} and a.posted_on
    group by 1, 2
    having count(*) >= {{ m.structuring_min_deposits }}
),

structuring as (
    select
        account_id,
        posted_on as alert_on,
        'structuring' as scenario,
        total_czk as amount_czk,
        deposits || ' cash deposits between ' || {{ m.cash_threshold_czk * m.structuring_floor_share }}
            || ' and ' || {{ m.cash_threshold_czk }} || ' CZK within {{ m.structuring_window_days }} days' as reason
    from structuring_windows
    -- one alert per run of deposits: skip windows that start inside the previous alert's window
    qualify coalesce(
        {{ dbt.datediff('lag(posted_on) over (partition by account_id order by posted_on)', 'posted_on', 'day') }},
        999) >= {{ m.structuring_window_days }}
),

-- 2. Pass-through: a large credit mostly sent or taken back out within a few days.
large_credits as (
    select account_id, posted_on, amount_czk, transaction_id
    from tx
    where direction = 'credit' and channel in ('cash deposit', 'incoming transfer')
      and amount_czk >= {{ m.pass_through_min_amount_czk }}
),

pass_through as (
    select
        c.account_id,
        c.posted_on as alert_on,
        'pass-through' as scenario,
        c.amount_czk,
        'credit of ' || cast(c.amount_czk as varchar) || ' CZK, ' || cast(sum(d.amount_czk) as varchar)
            || ' CZK out within {{ m.pass_through_window_days }} days' as reason
    from large_credits as c
    inner join tx as d
        on c.account_id = d.account_id
        and d.direction = 'debit' and d.is_customer_initiated
        and d.posted_on between c.posted_on and {{ dbt.dateadd('day', m.pass_through_window_days, 'c.posted_on') }}
    group by c.account_id, c.posted_on, c.amount_czk, c.transaction_id
    having sum(d.amount_czk) >= {{ m.pass_through_min_share }} * c.amount_czk
),

-- 3. Dormant account: months of silence, then a large credit.
customer_tx as (
    select
        account_id, posted_on, direction, amount_czk,
        lag(posted_on) over (partition by account_id order by posted_on, transaction_id) as previous_on
    from tx
    where is_customer_initiated
),

dormant as (
    select
        account_id,
        posted_on as alert_on,
        'dormant reactivation' as scenario,
        amount_czk,
        'credit of ' || cast(amount_czk as varchar) || ' CZK after '
            || cast({{ dbt.datediff('previous_on', 'posted_on', 'day') }} as varchar) || ' days without activity'
            as reason
    from customer_tx
    where direction = 'credit'
      and amount_czk >= {{ m.dormant_min_credit_czk }}
      and {{ dbt.datediff('previous_on', 'posted_on', 'day') }} >= {{ m.dormant_days }}
),

-- 4. Spike: a month's credits far above the account's own trailing six-month average.
months as (
    select
        account_id,
        month,
        credits_czk,
        avg(credits_czk) over (partition by account_id order by month rows between 6 preceding and 1 preceding)
            as trailing_avg_czk,
        count(*) over (partition by account_id order by month rows between 6 preceding and 1 preceding)
            as trailing_months
    from {{ ref('fct_account_months') }}
),

spike as (
    select
        account_id,
        month as alert_on,
        'turnover spike' as scenario,
        credits_czk as amount_czk,
        'credits of ' || cast(round(credits_czk, 0) as varchar) || ' CZK against a six-month average of '
            || cast(round(trailing_avg_czk, 0) as varchar) as reason
    from months
    where trailing_months >= 3
      and credits_czk >= {{ m.spike_min_month_czk }}
      and credits_czk >= {{ m.spike_multiple }} * trailing_avg_czk
),

alerts as (
    select * from structuring
    union all select * from pass_through
    union all select * from dormant
    union all select * from spike
)

select
    {{ dbt_utils.generate_surrogate_key(['a.scenario', 'a.account_id', 'a.alert_on']) }} as alert_id,
    a.scenario,
    a.account_id,
    acc.region,
    a.alert_on,
    a.amount_czk,
    a.reason,
    count(*) over (partition by a.account_id) as alerts_on_account,
    count(distinct a.scenario) over (partition by a.account_id) as scenarios_on_account
from alerts as a
inner join {{ ref('dim_accounts') }} as acc on a.account_id = acc.account_id
