{% macro dv_hash(expr) -%}
  {% if target.type == 'bigquery' -%}
    lower(to_hex(sha256({{ expr }})))
  {%- else -%}
    sha256({{ expr }})
  {%- endif %}
{%- endmacro %}

{% macro dv_current_timestamp() -%}
  {% if target.type == 'bigquery' %}current_timestamp(){% else %}current_timestamp{% endif %}
{%- endmacro %}

{# is_incremental() queries the warehouse even with compile --full-refresh. #}
{% macro dv_incremental() -%}
  {{ return(flags.WHICH != 'compile' and is_incremental()) }}
{%- endmacro %}

{% macro dv_text(expr) -%}
  cast({{ expr }} as {{ dbt.type_string() }})
{%- endmacro %}

{# Length prefixes distinguish nulls, empty strings and embedded separators. #}
{% macro dv_fingerprint(columns, bkcc=none) -%}
  {% set parts = [] %}
  {% if bkcc is not none %}
    {% do parts.append("'" ~ bkcc ~ ":'") %}
  {% endif %}
  {% for column in columns %}
    {% set value = dv_text(column) %}
    {% if bkcc is not none %}
      {% set value = 'trim(' ~ value ~ ')' %}
    {% endif %}
    {% do parts.append("coalesce(concat(" ~ dv_text('length(' ~ value ~ ')') ~ ", ':', " ~ value ~ "), '-:')") %}
  {% endfor %}
  {{ return(dv_hash('concat(' ~ parts | join(', ') ~ ')')) }}
{%- endmacro %}

{% macro generate_schema_name(custom_schema_name, node) -%}
  {% if not custom_schema_name %}
    {{ target.schema }}
  {% elif var('curated', false) and custom_schema_name == 'information_marts' %}
    {{ env_var('BQ_MARTS_DATASET', custom_schema_name) }}
  {% elif var('curated', false) %}
    {{ custom_schema_name }}
  {% else %}
    {{ target.schema }}_{{ custom_schema_name }}
  {% endif %}
{%- endmacro %}
