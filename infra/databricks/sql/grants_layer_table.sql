-- SELECT on one ${PHARMA_DBX_SEMANTIC_CATALOG} table that the Genie space lists as a data source.
-- Genie runs its SQL as the user, so the role needs to read these tables directly.
-- {{ROLE}} and {{LAYER_TABLE}} are set by pharma-infra databricks grants.
GRANT SELECT ON TABLE {{LAYER_TABLE}} TO `{{ROLE}}`;
