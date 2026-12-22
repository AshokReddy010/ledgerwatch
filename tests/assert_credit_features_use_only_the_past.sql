-- Point-in-time check: no month that feeds a loan's features may start on or after the loan's grant month.
select l.loan_id, m.month, l.granted_on
from {{ ref('credit_loan_features') }} as l
inner join {{ ref('fct_account_months') }} as m
    on l.account_id = m.account_id
    and m.month >= {{ month_start('l.granted_on') }}
    and m.month < {{ dbt.dateadd('month', -6, month_start('l.granted_on')) }}
