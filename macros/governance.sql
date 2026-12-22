{#-
  Snowflake governance applied by dbt after it builds a table. Rebuilding a table drops the policies on it, so
  they are attached again on every run. On DuckDB these macros render a no-op.
-#}

{% macro _on_snowflake(sql) -%}
    {%- if target.type == 'snowflake' -%}{{ sql }}{%- else -%}select 1{%- endif -%}
{%- endmacro %}

{% macro mask(column, policy, pii) -%}
    {{ ledgerwatch._on_snowflake(
        "alter table " ~ this ~ " modify column " ~ column
        ~ " set masking policy ledgerwatch.governance." ~ policy ~ " force; "
        ~ "alter table " ~ this ~ " modify column " ~ column
        ~ " set tag ledgerwatch.governance.pii = '" ~ pii ~ "'") }}
{%- endmacro %}

{% macro restrict_by_region(column='region') -%}
    {{ ledgerwatch._on_snowflake(
        "alter table " ~ this ~ " drop all row access policies; "
        ~ "alter table " ~ this ~ " add row access policy ledgerwatch.governance.region_access on (" ~ column ~ ")") }}
{%- endmacro %}

{% macro grant_read() -%}
    {{ ledgerwatch._on_snowflake(
        "grant select on table " ~ this ~ " to role ledgerwatch_analyst; "
        ~ "grant select on table " ~ this ~ " to role ledgerwatch_analyst_south_moravia") }}
{%- endmacro %}

{% macro grant_schema_usage() -%}
    {%- if target.type == 'snowflake' -%}
        {%- for schema in ['core', 'reconciliation', 'monitoring', 'credit'] -%}
            grant usage on schema {{ target.database }}.{{ schema }} to role ledgerwatch_analyst;
            grant usage on schema {{ target.database }}.{{ schema }} to role ledgerwatch_analyst_south_moravia;
        {% endfor -%}
    {%- else -%}select 1{%- endif -%}
{%- endmacro %}
