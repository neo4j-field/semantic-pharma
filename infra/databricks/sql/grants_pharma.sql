-- Least-privilege access for one role group on the two project catalogs.
-- {{ROLE}} is set by pharma-infra databricks grants for each role in turn.
-- Every arm reads ${PHARMA_DBX_DATA_CATALOG}. Only arm D uses ${PHARMA_DBX_SEMANTIC_CATALOG}, and it gets only what
-- its tools and the Genie space need. All arms run as the same role principal, so
-- these grants cannot keep arms W and N out of ${PHARMA_DBX_SEMANTIC_CATALOG}. The auditor flags any
-- arm W or N statement that touches it.
-- SQL UDF and view bodies run with the owner's privileges, so EXECUTE on the tools
-- functions and SELECT on the metric views need no grant on the tables they read.
-- The ref and memory tables are reached through the tools functions. The Genie
-- space tables in ref get SELECT from pharma-infra databricks grants once pharma-dbx deploy creates them.
-- BROWSE lets uc_describe read metadata without granting reads.
GRANT USE CATALOG, USE SCHEMA, SELECT ON CATALOG ${PHARMA_DBX_DATA_CATALOG} TO `{{ROLE}}`;
GRANT USE CATALOG, BROWSE ON CATALOG ${PHARMA_DBX_SEMANTIC_CATALOG} TO `{{ROLE}}`;
GRANT USE SCHEMA, SELECT ON SCHEMA ${PHARMA_DBX_SEMANTIC_CATALOG}.metrics TO `{{ROLE}}`;
GRANT USE SCHEMA, EXECUTE ON SCHEMA ${PHARMA_DBX_SEMANTIC_CATALOG}.tools TO `{{ROLE}}`;
GRANT USE SCHEMA ON SCHEMA ${PHARMA_DBX_SEMANTIC_CATALOG}.ref TO `{{ROLE}}`;
