-- Read access for one role group on the two project catalogs.
-- {{ROLE}} is set by infra/databricks/grants.sh for each role in turn.
-- Privileges granted on a catalog are inherited by its schemas and tables.
-- The PAT_KEY column mask and the IC_GOAL restriction (Open 5) are built in P4a, not here.
GRANT USE CATALOG, USE SCHEMA, SELECT ON CATALOG pharma_demo TO `{{ROLE}}`;
GRANT USE CATALOG, USE SCHEMA, SELECT, EXECUTE ON CATALOG pharma_semantic TO `{{ROLE}}`;
