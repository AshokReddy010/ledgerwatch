select
    cast(loan_id as integer) as loan_id,
    cast(account_id as integer) as account_id,
    {{ yymmdd_to_date('date') }} as granted_on,
    cast(amount as decimal(14, 2)) as amount_czk,
    cast(duration as integer) as duration_months,
    cast(payments as decimal(14, 2)) as monthly_payment_czk,
    status as status_code,
    case status
        when 'A' then 'finished, repaid'
        when 'B' then 'finished, not repaid'
        when 'C' then 'running, up to date'
        when 'D' then 'running, in arrears'
    end as status,
    status in ('A', 'B') as is_finished,
    status in ('B', 'D') as is_bad
from {{ source('bank', 'loan') }}
