-- ABAC variant. Run 40_governance.sql functions first. Needs governed tags.
-- Written by hand with the default resource names. pharma-dbx compile fills in
-- the environment's catalogs and scoped tag key and writes
-- sql/41_governance_abac.sql. Each policy matches the governed tag value that
-- names the shared policy it enforces.
-- Every statement is safe to run again.

SET TAG ON COLUMN pharma_demo.raw_3p.pathpt_lvl.`pat_key` `pharma_governance` = `pol_phi_02`;

CREATE OR REPLACE POLICY pol_phi_02_column_mask
ON SCHEMA pharma_demo.raw_3p
COMMENT 'POL-PHI-02'
COLUMN MASK pharma_semantic.tools.gov_mask_pol_phi_02
TO `account users`
FOR TABLES
MATCH COLUMNS has_tag_value('pharma_governance', 'pol_phi_02') AS masked_col
ON COLUMN masked_col;

SET TAG ON TABLE pharma_demo.core.ic_goal `pharma_governance` = `pol_ic_03`;

CREATE OR REPLACE POLICY pol_ic_03_row_filter
ON SCHEMA pharma_demo.core
COMMENT 'POL-IC-03'
ROW FILTER pharma_semantic.tools.gov_filter_pol_ic_03
TO `account users`
FOR TABLES
WHEN has_tag_value('pharma_governance', 'pol_ic_03');
