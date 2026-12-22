-- Each loan's schedule against the repayments posted. One installment falls due each month after the loan is
-- granted, up to its duration or the end of the data.
with repayments as (
    select
        account_id,
        count(*) as installments_paid,
        sum(amount_czk) as repaid_czk,
        min(posted_on) as first_repayment_on,
        max(posted_on) as last_repayment_on,
        max(abs(amount_czk)) as largest_repayment_czk
    from {{ ref('stg_transactions') }}
    where purpose = 'loan repayment'
    group by 1
),

loans as (
    select
        l.*,
        case
            when {{ months_between('l.granted_on', var_date('as_of_date')) }} - 1 < l.duration_months
                then {{ months_between('l.granted_on', var_date('as_of_date')) }} - 1
            else l.duration_months
        end as installments_due
    from {{ ref('stg_loans') }} as l
)

select
    l.loan_id,
    l.account_id,
    l.granted_on,
    l.amount_czk,
    l.duration_months,
    l.monthly_payment_czk,
    l.status_code,
    l.status,
    l.is_bad,
    l.installments_due,
    coalesce(r.installments_paid, 0) as installments_paid,
    l.installments_due - coalesce(r.installments_paid, 0) as installments_short,
    l.installments_due * l.monthly_payment_czk as scheduled_to_date_czk,
    coalesce(r.repaid_czk, 0) as repaid_czk,
    l.installments_due * l.monthly_payment_czk - coalesce(r.repaid_czk, 0) as shortfall_czk,
    r.first_repayment_on,
    {{ dbt.datediff('l.granted_on', 'r.first_repayment_on', 'day') }} as days_to_first_repayment,
    case
        when l.installments_due - coalesce(r.installments_paid, 0) >= 3 then 'three or more installments behind'
        when l.installments_due - coalesce(r.installments_paid, 0) > 0 then 'behind'
        else 'up to date'
    end as repayment_position
from loans as l
left join repayments as r on l.account_id = r.account_id
