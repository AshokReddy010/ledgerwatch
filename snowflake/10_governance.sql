-- Governance objects, created once by LEDGERWATCH_ADMIN. dbt attaches them to its tables on every run
-- (macros/governance.sql), because rebuilding a table drops the policies set on it.

use role ledgerwatch_admin;
use schema ledgerwatch.governance;

-- Classification: every personal or identifying column carries a tag, so it can be found and audited.
create tag if not exists pii allowed_values 'direct', 'quasi'
    comment = 'direct: identifies a person or account on its own. quasi: identifies in combination.';

-- Birth date: compliance sees it; everyone else sees 1 January of the year, enough for age bands.
create masking policy if not exists mask_birth_date as (val date) returns date ->
    case
        when is_role_in_session('LEDGERWATCH_COMPLIANCE') or is_role_in_session('LEDGERWATCH_TRANSFORMER') then val
        else date_from_parts(year(val), 1, 1)
    end
    comment = 'Full birth date for compliance; year only for other roles';

create masking policy if not exists mask_gender as (val varchar) returns varchar ->
    case
        when is_role_in_session('LEDGERWATCH_COMPLIANCE') or is_role_in_session('LEDGERWATCH_TRANSFORMER') then val
        else null
    end
    comment = 'Gender is a protected characteristic: visible to compliance only (fairness reviews)';

-- Counterparty account numbers: last three digits only, outside compliance.
create masking policy if not exists mask_account_number as (val varchar) returns varchar ->
    case
        when val is null then null
        when is_role_in_session('LEDGERWATCH_COMPLIANCE') or is_role_in_session('LEDGERWATCH_TRANSFORMER') then val
        else '*****' || right(val, 3)
    end
    comment = 'Partner account numbers masked to the last three digits outside compliance';

-- Row access by region: which roles may see which regions' accounts and alerts. '*' means every region.
create table if not exists region_entitlements (role_name varchar, region varchar);
merge into region_entitlements as t
using (
    select 'LEDGERWATCH_ANALYST' as role_name, '*' as region
    union all select 'LEDGERWATCH_ANALYST_SOUTH_MORAVIA', 'south Moravia'
) as s
on t.role_name = s.role_name and t.region = s.region
when not matched then insert (role_name, region) values (s.role_name, s.region);

create row access policy if not exists region_access as (row_region varchar) returns boolean ->
    is_role_in_session('LEDGERWATCH_COMPLIANCE')
    or is_role_in_session('LEDGERWATCH_TRANSFORMER')
    or exists (
        select 1 from ledgerwatch.governance.region_entitlements as e
        where e.role_name = current_role() and (e.region = '*' or e.region = row_region)
    )
    comment = 'Compliance and the pipeline see every region; analysts see the regions they are entitled to';

grant usage on schema ledgerwatch.governance to role ledgerwatch_analyst_south_moravia;

-- dbt (the transformer) attaches the policies and tags to the tables it builds.
grant apply on masking policy mask_birth_date to role ledgerwatch_transformer;
grant apply on masking policy mask_gender to role ledgerwatch_transformer;
grant apply on masking policy mask_account_number to role ledgerwatch_transformer;
grant apply on row access policy region_access to role ledgerwatch_transformer;
grant apply on tag pii to role ledgerwatch_transformer;
grant select on table region_entitlements to role ledgerwatch_transformer;
