-- Read-only foreign catalog over the SUPPLY_DEMO Lakehouse (C1: supply_demo.dbo.<table>).
-- create_volume_for_lakehouse_files is off because the Lakehouse Files area holds only
-- staging and smoke files, which the agents must not see.
CREATE FOREIGN CATALOG IF NOT EXISTS supply_demo USING CONNECTION {{DATABRICKS_ONELAKE_CONNECTION}}
OPTIONS (data_item '{{FABRIC_LAKEHOUSE_ID}}', item_type 'Lakehouse', create_volume_for_lakehouse_files 'false');
