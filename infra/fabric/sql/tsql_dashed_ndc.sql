-- Trap check: Fabric XREF NDC values keep their dashes, as in 99101-0101-05.
-- Joins to the Databricks product table must strip them with REPLACE.
SET NOCOUNT ON;
SELECT MATERIAL_ID, NDC, REPLACE(NDC, '-', '') AS NDC11
FROM dbo.MATERIAL_NDC_XREF
ORDER BY MATERIAL_ID;
