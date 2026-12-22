-- Standing orders on file against the transfers actually made. An order matches a transfer on the same account to
-- the same payee bank and account. Orders carry no start date, so an order is due every month from its first
-- execution to the end of the data.
with orders as (
    select * from {{ ref('stg_standing_orders') }}
),

executions as (
    select
        o.order_id,
        {{ month_start('t.posted_on') }} as month,
        count(*) as payments,
        sum(t.amount_czk) as paid_czk,
        sum(case when t.amount_czk <> o.amount_czk then 1 else 0 end) as off_amount_payments
    from orders as o
    inner join {{ ref('stg_transactions') }} as t
        on o.account_id = t.account_id
        and o.payee_bank = t.partner_bank
        and o.payee_account = t.partner_account
        and t.channel = 'outgoing transfer'
    group by 1, 2
),

per_order as (
    select
        order_id,
        min(month) as first_paid_month,
        max(month) as last_paid_month,
        count(*) as months_paid,
        sum(payments) as payments,
        sum(paid_czk) as paid_czk,
        sum(off_amount_payments) as off_amount_payments
    from executions
    group by 1
),

last_month as (
    select {{ month_start('max(posted_on)') }} as month from {{ ref('stg_transactions') }}
)

select
    o.order_id,
    o.account_id,
    o.purpose,
    o.payee_bank,
    o.amount_czk,
    p.first_paid_month,
    p.last_paid_month,
    coalesce(p.payments, 0) as payments,
    coalesce(p.paid_czk, 0) as paid_czk,
    coalesce(p.off_amount_payments, 0) as off_amount_payments,
    coalesce(p.months_paid, 0) as months_paid,
    case when p.order_id is null then 0
         else {{ months_between('p.first_paid_month', 'l.month') }} + 1 end as months_due,
    case when p.order_id is null then 0
         else {{ months_between('p.first_paid_month', 'p.last_paid_month') }} + 1 - p.months_paid end as months_missed,
    case
        when p.order_id is null then 'never executed'
        when p.last_paid_month < l.month then 'stopped while on file'
        when {{ months_between('p.first_paid_month', 'p.last_paid_month') }} + 1 > p.months_paid then 'missed months'
        else 'executing as ordered'
    end as status
from orders as o
left join per_order as p on o.order_id = p.order_id
cross join last_month as l
