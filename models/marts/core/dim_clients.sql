{{ config(post_hook=[
    "{{ ledgerwatch.mask('birth_date', 'mask_birth_date', 'quasi') }}",
    "{{ ledgerwatch.mask('gender', 'mask_gender', 'quasi') }}",
    "{{ ledgerwatch.restrict_by_region() }}",
]) }}
-- Birth date and gender are personal data: on Snowflake they are masked for every role but compliance.
select
    c.client_id,
    c.district_id,
    d.region,
    c.birth_date,
    c.gender,
    floor({{ dbt.datediff('c.birth_date', var_date('as_of_date'), 'day') }} / 365.25) as age_at_end_of_data
from {{ ref('stg_clients') }} as c
left join {{ ref('stg_districts') }} as d on c.district_id = d.district_id
