select
    cast(order_id as integer) as order_id,
    cast(account_id as integer) as account_id,
    bank_to as payee_bank,
    account_to as payee_account,
    cast(amount as decimal(14, 2)) as amount_czk,
    case k_symbol
        when 'SIPO' then 'household'
        when 'POJISTNE' then 'insurance'
        when 'UVER' then 'loan'
        when 'LEASING' then 'leasing'
        else 'unspecified'
    end as purpose
from {{ source('bank', 'order') }}
