-- Above- and below-the-line testing for the pass-through scenario: how many alerts, and on how many accounts,
-- each combination of thresholds would raise. The chosen setting is marked; the grid is the evidence for it.
{% set m = var('monitoring') %}
{% set windows = [1, 3, 7] %}
{% set shares = [0.8, 0.9, 1.0] %}
{% set minimums = [20000, 30000, 40000, 50000, 60000, 70000] %}

with credits as (
    select account_id, transaction_id, posted_on, amount_czk
    from {{ ref('fct_transactions') }}
    where direction = 'credit' and channel in ('cash deposit', 'incoming transfer') and amount_czk >= {{ minimums | min }}
),

outflows as (
    {% for w in windows %}
    select c.transaction_id, c.account_id, c.amount_czk, {{ w }} as window_days, sum(d.amount_czk) as out_czk
    from credits as c
    inner join {{ ref('fct_transactions') }} as d
        on c.account_id = d.account_id
        and d.direction = 'debit' and d.is_customer_initiated
        and d.posted_on between c.posted_on and {{ dbt.dateadd('day', w, 'c.posted_on') }}
    group by c.transaction_id, c.account_id, c.amount_czk
    {% if not loop.last %}union all{% endif %}
    {% endfor %}
),

grid as (
    {% for w in windows %}{% for s in shares %}{% for mn in minimums %}
    select {{ w }} as window_days, {{ s }} as min_share_out, {{ mn }} as min_credit_czk,
        count(*) as alerts, count(distinct account_id) as accounts
    from outflows
    where window_days = {{ w }} and amount_czk >= {{ mn }} and out_czk >= {{ s }} * amount_czk
    {% if not loop.last %}union all{% endif %}
    {% endfor %}{% if not loop.last %}union all{% endif %}{% endfor %}{% if not loop.last %}union all{% endif %}{% endfor %}
)

select
    *,
    window_days = {{ m.pass_through_window_days }}
        and min_share_out = {{ m.pass_through_min_share }}
        and min_credit_czk = {{ m.pass_through_min_amount_czk }} as is_current_setting
from grid
