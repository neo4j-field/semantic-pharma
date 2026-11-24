-- Read access for one role group on the OneLake foreign catalog.
-- Foreign catalogs are read-only, so SELECT is the most a role can get.
GRANT USE CATALOG, USE SCHEMA, SELECT ON CATALOG ${PHARMA_DBX_FOREIGN_CATALOG} TO `{{ROLE}}`;
