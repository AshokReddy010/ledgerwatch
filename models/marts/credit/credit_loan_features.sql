-- One row per loan: what the bank could have known on the day it granted the loan, and how the loan turned out.
-- Every account feature uses activity strictly before granted_on, so the model never sees the future.
with loans as (
    select * from {{ ref('stg_loans') }}
),

history as (
    select
        l.loan_id,
        m.month,
        m.credits_czk,
        m.debits_czk,
        m.cash_out_czk,
        m.closing_balance_czk,
        m.lowest_daily_balance_czk,
        m.days_closed_negative,
        m.penalty_interest_postings,
        m.pension_czk
    from loans as l
    inner join {{ ref('fct_account_months') }} as m
        on l.account_id = m.account_id
        and m.month < {{ month_start('l.granted_on') }}
        and m.month >= {{ dbt.dateadd('month', -6, month_start('l.granted_on')) }}
),

six_months as (
    select
        loan_id,
        count(*) as months_of_history,
        avg(credits_czk) as avg_monthly_credits_czk,
        avg(debits_czk) as avg_monthly_debits_czk,
        avg(closing_balance_czk) as avg_closing_balance_czk,
        min(lowest_daily_balance_czk) as lowest_balance_czk,
        sum(days_closed_negative) as days_closed_negative,
        sum(penalty_interest_postings) as penalty_interest_postings,
        sum(cash_out_czk) / nullif(sum(debits_czk), 0) as cash_share_of_debits,
        max(case when pension_czk > 0 then 1 else 0 end) = 1 as receives_pension
    from history
    group by 1
),

owner as (
    select d.account_id, c.birth_date, c.gender
    from {{ ref('stg_dispositions') }} as d
    inner join {{ ref('stg_clients') }} as c on d.client_id = c.client_id
    where d.role = 'owner'
),

cards_before as (
    select d.account_id, count(*) as cards
    from {{ ref('stg_cards') }} as c
    inner join {{ ref('stg_dispositions') }} as d on c.disposition_id = d.disposition_id
    inner join loans as l on d.account_id = l.account_id and c.issued_on < l.granted_on
    group by 1
)

select
    l.loan_id,
    l.account_id,
    l.granted_on,
    l.amount_czk,
    l.duration_months,
    l.monthly_payment_czk,
    {{ dbt.datediff('a.opened_on', 'l.granted_on', 'day') }} as account_age_days,
    a.statement_frequency,
    floor({{ dbt.datediff('o.birth_date', 'l.granted_on', 'day') }} / 365.25) as owner_age,
    o.gender as owner_gender,
    coalesce(cb.cards, 0) > 0 as had_card,
    s.months_of_history,
    s.avg_monthly_credits_czk,
    s.avg_monthly_debits_czk,
    s.avg_closing_balance_czk,
    s.lowest_balance_czk,
    s.days_closed_negative,
    s.penalty_interest_postings,
    s.cash_share_of_debits,
    s.receives_pension,
    l.monthly_payment_czk / nullif(s.avg_monthly_credits_czk, 0) as payment_to_income,
    d.average_salary_czk as district_average_salary_czk,
    d.unemployment_rate_1996 as district_unemployment_1996,
    d.region,
    l.status_code,
    l.is_finished,
    l.is_bad as defaulted
from loans as l
inner join {{ ref('stg_accounts') }} as a on l.account_id = a.account_id
inner join {{ ref('stg_districts') }} as d on a.district_id = d.district_id
left join owner as o on l.account_id = o.account_id
left join cards_before as cb on l.account_id = cb.account_id
left join six_months as s on l.loan_id = s.loan_id
