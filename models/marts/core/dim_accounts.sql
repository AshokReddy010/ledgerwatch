{{ config(post_hook=["{{ ledgerwatch.restrict_by_region() }}"]) }}
with owners as (
    select account_id, client_id as owner_client_id
    from {{ ref('stg_dispositions') }}
    where role = 'owner'
),

disponents as (
    select account_id, count(*) as disponents
    from {{ ref('stg_dispositions') }}
    where role = 'disponent'
    group by 1
),

cards as (
    select
        d.account_id,
        count(*) as cards,
        max(case c.card_type when 'gold' then 3 when 'classic' then 2 else 1 end) as best_card_rank
    from {{ ref('stg_cards') }} as c
    inner join {{ ref('stg_dispositions') }} as d on c.disposition_id = d.disposition_id
    group by 1
)

select
    a.account_id,
    a.district_id,
    dist.district_name,
    dist.region,
    a.opened_on,
    a.statement_frequency,
    o.owner_client_id,
    coalesce(dp.disponents, 0) > 0 as has_disponent,
    coalesce(c.cards, 0) as cards,
    case c.best_card_rank when 3 then 'gold' when 2 then 'classic' when 1 then 'junior' else 'none' end as best_card,
    l.loan_id,
    l.loan_id is not null as has_loan
from {{ ref('stg_accounts') }} as a
left join {{ ref('stg_districts') }} as dist on a.district_id = dist.district_id
left join owners as o on a.account_id = o.account_id
left join disponents as dp on a.account_id = dp.account_id
left join cards as c on a.account_id = c.account_id
left join {{ ref('stg_loans') }} as l on a.account_id = l.account_id
