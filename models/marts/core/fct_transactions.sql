{{ config(
    materialized='incremental',
    unique_key='transaction_id',
    incremental_strategy='merge' if target.type == 'snowflake' else 'delete+insert',
    on_schema_change='fail',
    post_hook=["{{ ledgerwatch.mask('partner_account', 'mask_account_number', 'direct') }}"]
) }}
-- Incremental: each run reprocesses the last 3 days already loaded, so late postings for a day are picked up.
select
    t.transaction_id,
    t.account_id,
    a.district_id,
    t.posted_on,
    {{ month_start('t.posted_on') }} as posted_month,
    t.direction,
    t.channel,
    t.purpose,
    t.amount_czk,
    t.signed_amount_czk,
    t.balance_after_czk,
    t.partner_bank,
    t.partner_account,
    t.purpose not in ('interest', 'statement fee', 'penalty interest') as is_customer_initiated
from {{ ref('stg_transactions') }} as t
inner join {{ ref('stg_accounts') }} as a on t.account_id = a.account_id
{% if is_incremental() %}
where t.posted_on >= (select {{ dbt.dateadd('day', -3, 'max(posted_on)') }} from {{ this }})
{% endif %}
