-- LedgerWatch on Snowflake: one-time account setup, run once as ACCOUNTADMIN (Snowsight worksheet).
-- Everything after this runs as the service user with least-privilege roles, from CI or scripts/.

use role accountadmin;

---------------------------------------------------------------------------------------------------------------
-- Cost guardrails first: an extra-small warehouse that suspends after a minute, and a monthly credit cap.
---------------------------------------------------------------------------------------------------------------
create resource monitor if not exists ledgerwatch_monitor
    with credit_quota = 40 frequency = monthly start_timestamp = immediately
    triggers on 75 percent do notify
             on 90 percent do suspend
             on 100 percent do suspend_immediate;

create warehouse if not exists ledgerwatch_wh
    warehouse_size = xsmall auto_suspend = 60 auto_resume = true initially_suspended = true
    resource_monitor = ledgerwatch_monitor
    comment = 'LedgerWatch: loads, dbt and the app. Suspends after 60 seconds idle.';

---------------------------------------------------------------------------------------------------------------
-- Roles. Functional roles get privileges; people and services get roles. All roll up to SYSADMIN.
--   loader       writes RAW only
--   transformer  reads RAW, builds the analytics schemas (dbt)
--   analyst      reads the marts; personal data masked; regional analysts see only their region's rows
--   compliance   reads everything, unmasked, including alerts
---------------------------------------------------------------------------------------------------------------
create role if not exists ledgerwatch_admin;
create role if not exists ledgerwatch_loader;
create role if not exists ledgerwatch_transformer;
create role if not exists ledgerwatch_analyst;
create role if not exists ledgerwatch_compliance;
-- A regional analyst: no inheritance from LEDGERWATCH_ANALYST, so only its region entitlement applies.
create role if not exists ledgerwatch_analyst_south_moravia;

grant role ledgerwatch_loader to role ledgerwatch_admin;
grant role ledgerwatch_transformer to role ledgerwatch_admin;
grant role ledgerwatch_compliance to role ledgerwatch_admin;
grant role ledgerwatch_analyst to role ledgerwatch_compliance;
grant role ledgerwatch_analyst_south_moravia to role ledgerwatch_admin;
grant role ledgerwatch_admin to role sysadmin;

grant usage on warehouse ledgerwatch_wh to role ledgerwatch_loader;
grant usage on warehouse ledgerwatch_wh to role ledgerwatch_transformer;
grant usage on warehouse ledgerwatch_wh to role ledgerwatch_analyst;
grant usage on warehouse ledgerwatch_wh to role ledgerwatch_analyst_south_moravia;
grant operate on warehouse ledgerwatch_wh to role ledgerwatch_admin;

---------------------------------------------------------------------------------------------------------------
-- Database, landing schema, governance schema.
---------------------------------------------------------------------------------------------------------------
create database if not exists ledgerwatch comment = 'LedgerWatch: Berka bank data, reconciliation, monitoring, credit risk';
grant ownership on database ledgerwatch to role ledgerwatch_admin copy current grants;

use role ledgerwatch_admin;
use database ledgerwatch;

create schema if not exists raw comment = 'Bank files as delivered, all text; written only by the loader';
create schema if not exists governance comment = 'Masking and row access policies, tags, entitlements';
create schema if not exists ops comment = 'Streams, tasks and the change feed';

grant usage on database ledgerwatch to role ledgerwatch_loader;
grant usage on database ledgerwatch to role ledgerwatch_transformer;
grant usage on database ledgerwatch to role ledgerwatch_analyst;
grant usage on database ledgerwatch to role ledgerwatch_analyst_south_moravia;
grant usage, create table, create stage, create file format on schema raw to role ledgerwatch_loader;
grant usage on schema raw to role ledgerwatch_transformer;
grant select on future tables in schema raw to role ledgerwatch_transformer;
grant create schema on database ledgerwatch to role ledgerwatch_transformer;
grant usage, create table, create stream, create task on schema ops to role ledgerwatch_loader;
grant usage on schema governance to role ledgerwatch_transformer;
grant usage on schema governance to role ledgerwatch_analyst;

create file format if not exists raw.bank_asc
    type = csv field_delimiter = ';' skip_header = 1 field_optionally_enclosed_by = '"'
    null_if = ('') empty_field_as_null = true encoding = 'UTF8'
    comment = 'The PKDD''99 .asc files: semicolon separated, quoted text, one header row';
grant usage on file format raw.bank_asc to role ledgerwatch_loader;

create stage if not exists raw.bank_files
    directory = (enable = true)
    comment = 'Internal stage for the bank files, one folder per table';
grant read, write on stage raw.bank_files to role ledgerwatch_loader;

---------------------------------------------------------------------------------------------------------------
-- Service user for CI, with no password and no key: workload identity federation. Snowflake accepts the
-- OIDC token that GitHub Actions issues to a job in this repository's "snowflake" environment, and nothing else.
---------------------------------------------------------------------------------------------------------------
use role accountadmin;
create user if not exists ledgerwatch_svc
    type = service
    workload_identity = (
        type = oidc
        issuer = 'https://token.actions.githubusercontent.com'
        -- GitHub's subject names the owner and repository with their immutable IDs, so a renamed or
        -- re-created repository of the same name cannot sign in as this user.
        subject = 'repo:AshokReddy010@157133758/ledgerwatch@1507765809:environment:snowflake'
        oidc_audience_list = ('snowflakecomputing.com')
    )
    default_role = ledgerwatch_transformer
    default_warehouse = ledgerwatch_wh
    -- Only the role a session asks for is active, so an analyst session cannot borrow compliance.
    default_secondary_roles = ()
    comment = 'LedgerWatch CI: loads, dbt, policy tests. Signs in with GitHub OIDC only.';
grant role ledgerwatch_loader to user ledgerwatch_svc;
grant role ledgerwatch_transformer to user ledgerwatch_svc;
-- The policy tests sign in as an analyst and as compliance to prove masking and row access work.
grant role ledgerwatch_analyst to user ledgerwatch_svc;
grant role ledgerwatch_compliance to user ledgerwatch_svc;
grant role ledgerwatch_analyst_south_moravia to user ledgerwatch_svc;
-- Applying masking and row access policies to tables needs this account-level privilege.
grant apply masking policy on account to role ledgerwatch_admin;
grant apply row access policy on account to role ledgerwatch_admin;
grant apply tag on account to role ledgerwatch_admin;
-- The loader owns the change-feed tasks and runs them on demand.
grant execute task on account to role ledgerwatch_loader;
grant role ledgerwatch_admin to user ledgerwatch_svc;
