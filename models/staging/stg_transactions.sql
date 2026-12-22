-- One row per posting. Amounts are unsigned in the file; the sign comes from the type: PRIJEM (credit) adds,
-- VYDAJ (debit) and VYBER (cash withdrawal) subtract.
select
    cast(trans_id as integer) as transaction_id,
    cast(account_id as integer) as account_id,
    {{ yymmdd_to_date('date') }} as posted_on,
    case type when 'PRIJEM' then 'credit' else 'debit' end as direction,
    case operation
        when 'VKLAD' then 'cash deposit'
        when 'VYBER' then 'cash withdrawal'
        when 'VYBER KARTOU' then 'card withdrawal'
        when 'PREVOD Z UCTU' then 'incoming transfer'
        when 'PREVOD NA UCET' then 'outgoing transfer'
        else 'bank posting'  -- interest credited has no operation
    end as channel,
    case trim(coalesce(k_symbol, ''))
        when 'UROK' then 'interest'
        when 'SLUZBY' then 'statement fee'
        when 'SANKC. UROK' then 'penalty interest'
        when 'SIPO' then 'household'
        when 'POJISTNE' then 'insurance'
        when 'DUCHOD' then 'pension'
        when 'UVER' then 'loan repayment'
        else 'unspecified'
    end as purpose,
    cast(amount as decimal(14, 2)) as amount_czk,
    case when type = 'PRIJEM' then 1 else -1 end * cast(amount as decimal(14, 2)) as signed_amount_czk,
    cast(balance as decimal(14, 2)) as balance_after_czk,
    nullif(trim(bank), '') as partner_bank,
    nullif(trim("ACCOUNT"), '') as partner_account  -- ACCOUNT is reserved on Snowflake
from {{ source('bank', 'trans') }}
