-- Smoke-only UC table for the Genie check. pharma-infra teardown smoke drops the whole schema.
-- PROD_NDC11 holds undashed NDCs, so a join to the federated XREF needs REPLACE.
CREATE SCHEMA IF NOT EXISTS ${PHARMA_DBX_DATA_CATALOG}.p1_smoke
COMMENT 'P1 smoke-test objects. Safe to drop.';
CREATE OR REPLACE TABLE ${PHARMA_DBX_DATA_CATALOG}.p1_smoke.product_smoke (
    prod_ndc11 STRING COMMENT '11-digit NDC without dashes',
    brand_name STRING COMMENT 'Product brand name'
) COMMENT 'P1 smoke table for the Genie check';
INSERT INTO ${PHARMA_DBX_DATA_CATALOG}.p1_smoke.product_smoke VALUES
    ('99101010105', 'SMOKE BRAND A'),
    ('99101010110', 'SMOKE BRAND A'),
    ('99101020205', 'SMOKE BRAND B'),
    ('99101030325', 'SMOKE BRAND C'),
    ('99101030350', 'SMOKE BRAND C');
GRANT USE SCHEMA, SELECT ON SCHEMA ${PHARMA_DBX_DATA_CATALOG}.p1_smoke TO `{{GENIE_SMOKE_ROLE}}`;
