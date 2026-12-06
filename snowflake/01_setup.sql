-- =====================================================================
-- 01_setup.sql
-- Run once in a Snowsight worksheet.
-- Creates warehouses, databases, schemas, roles and grants.
-- Replace <YOUR_USERNAME> with your Snowflake login name before running.
-- =====================================================================

-- ---------- Warehouses, databases, schemas ----------
use role sysadmin;

-- X-Small = cheapest size. auto_suspend = 60 seconds so you don't burn credits.
create warehouse if not exists LOADING_WH
  warehouse_size = 'XSMALL' auto_suspend = 60 auto_resume = true initially_suspended = true;

create warehouse if not exists TRANSFORM_WH
  warehouse_size = 'XSMALL' auto_suspend = 60 auto_resume = true initially_suspended = true;

-- RAW: data exactly as received. ANALYTICS: everything dbt builds.
create database if not exists RAW;
create database if not exists ANALYTICS;

create schema if not exists RAW.UTILS;               -- file formats and stage
create schema if not exists RAW.MEDICOVER_CORE;      -- insurer's own systems
create schema if not exists RAW.PARTNER_BORDEREAUX;  -- monthly hospital files

-- ---------- Roles ----------
use role securityadmin;

create role if not exists LOADER;       -- loads files into RAW
create role if not exists TRANSFORMER;  -- dbt: reads RAW, builds ANALYTICS
create role if not exists REPORTER;     -- Power BI / Fabric: reads marts only

grant role LOADER      to role sysadmin;
grant role TRANSFORMER to role sysadmin;
grant role REPORTER    to role sysadmin;

-- LOADER
grant usage on warehouse LOADING_WH to role LOADER;
grant usage on database RAW to role LOADER;
grant all on all schemas in database RAW to role LOADER;
grant all on future schemas in database RAW to role LOADER;

-- TRANSFORMER (read-only on RAW, full control of ANALYTICS)
grant usage on warehouse TRANSFORM_WH to role TRANSFORMER;
grant usage on database RAW to role TRANSFORMER;
grant usage on all schemas in database RAW to role TRANSFORMER;
grant usage on future schemas in database RAW to role TRANSFORMER;
grant select on all tables in database RAW to role TRANSFORMER;
grant select on future tables in database RAW to role TRANSFORMER;
grant all on database ANALYTICS to role TRANSFORMER;

-- REPORTER (read-only on ANALYTICS)
grant usage on warehouse TRANSFORM_WH to role REPORTER;
grant usage on database ANALYTICS to role REPORTER;
grant usage on future schemas in database ANALYTICS to role REPORTER;
grant select on future tables in database ANALYTICS to role REPORTER;
grant select on future views in database ANALYTICS to role REPORTER;

-- Give yourself the roles for development
grant role LOADER      to user <YOUR_USERNAME>;
grant role TRANSFORMER to user <YOUR_USERNAME>;

-- ---------- Service user for CI (GitHub Actions) ----------
-- Snowflake service users sign in with a key pair, not a password.
-- 1. On your laptop:
--      openssl genrsa 2048 | openssl pkcs8 -topk8 -inform PEM -out dbt_ci_key.p8 -nocrypt
--      openssl rsa -in dbt_ci_key.p8 -pubout -out dbt_ci_key.pub
-- 2. Paste the public key (without the BEGIN/END lines) below.
-- 3. Store the private key (.p8 contents) as a GitHub secret. Never commit it.
use role useradmin;

create user if not exists DBT_CI_USER
  type = service
  default_role = TRANSFORMER
  default_warehouse = TRANSFORM_WH
  rsa_public_key = '<PASTE_PUBLIC_KEY_HERE>';

use role securityadmin;
grant role TRANSFORMER to user DBT_CI_USER;
