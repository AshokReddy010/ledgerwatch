{{ config(severity='warn') }}
-- Guardrail on tuning: no scenario should alert on more than 5% of accounts. A threshold typo would bury analysts.
select scenario, count(distinct account_id) as accounts
from {{ ref('mon_alerts') }}
group by 1
having count(distinct account_id) > 0.05 * (select count(*) from {{ ref('dim_accounts') }})
