-- Read-only foreign catalog over the ${FABRIC_LAKEHOUSE_NAME} Lakehouse (C1: ${PHARMA_DBX_FOREIGN_CATALOG}.dbo.<table>).
-- create_volume_for_lakehouse_files is off because the Lakehouse Files area holds only
-- staging and smoke files, which the agents must not see.
CREATE FOREIGN CATALOG IF NOT EXISTS ${PHARMA_DBX_FOREIGN_CATALOG} USING CONNECTION {{DATABRICKS_ONELAKE_CONNECTION}}
OPTIONS (data_item '{{FABRIC_LAKEHOUSE_ID}}', item_type 'Lakehouse', create_volume_for_lakehouse_files 'false');
