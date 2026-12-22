{#- The few places DuckDB and Snowflake spell things differently. Everything else is shared SQL. -#}

{% macro make_date(year, month, day) -%}
    {{ return(adapter.dispatch('make_date', 'ledgerwatch')(year, month, day)) }}
{%- endmacro %}
{% macro default__make_date(year, month, day) -%}make_date({{ year }}, {{ month }}, {{ day }}){%- endmacro %}
{% macro snowflake__make_date(year, month, day) -%}date_from_parts({{ year }}, {{ month }}, {{ day }}){%- endmacro %}

{#- The bank writes dates as YYMMDD (cards add " 00:00:00"). All dates in the data are 19xx. -#}
{% macro yymmdd_to_date(column) -%}
    {{ ledgerwatch.make_date(
        '1900 + cast(substr(' ~ column ~ ', 1, 2) as integer)',
        'cast(substr(' ~ column ~ ', 3, 2) as integer)',
        'cast(substr(' ~ column ~ ', 5, 2) as integer)') }}
{%- endmacro %}

{% macro month_start(column) -%}
    {{ return(adapter.dispatch('month_start', 'ledgerwatch')(column)) }}
{%- endmacro %}
{% macro default__month_start(column) -%}cast(date_trunc('month', {{ column }}) as date){%- endmacro %}

{% macro months_between(start_date, end_date) -%}
    {{ dbt.datediff(start_date, end_date, 'month') }}
{%- endmacro %}

{% macro var_date(name) -%}cast('{{ var(name) }}' as date){%- endmacro %}
