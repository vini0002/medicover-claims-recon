{#
  How schemas get named:
    prod -> STAGING, INTERMEDIATE, MARTS (clean names for Power BI)
    dev  -> DBT_VINI_STAGING, DBT_VINI_MARTS ... (your own sandbox)
    ci   -> DBT_CI_PR_12_STAGING ... (one sandbox per pull request)
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- set default_schema = target.schema -%}
    {%- if custom_schema_name is none -%}
        {{ default_schema }}
    {%- elif target.name == 'prod' -%}
        {{ custom_schema_name | trim }}
    {%- else -%}
        {{ default_schema }}_{{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
