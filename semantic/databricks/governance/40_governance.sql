-- Governance functions, then masks and row filters set on each table.
-- Written by hand with the default resource names. pharma-dbx compile fills in
-- the environment's catalogs and role groups and writes sql/40_governance.sql.
-- Each mask and row filter enforces a policy in semantic/shared/knowledge, and
-- each function's COMMENT is that policy's id and text.
-- Each control is dropped first, so every statement is safe to run again.

CREATE OR REPLACE FUNCTION pharma_semantic.tools.gov_mask_pol_phi_02(val STRING)
RETURNS STRING
COMMENT 'POL-PHI-02: Patient keys (pat_key) must never appear in query results or answers, for any role or purpose.'
RETURN '***MASKED***';

CREATE OR REPLACE FUNCTION pharma_semantic.tools.gov_filter_pol_ic_03()
RETURNS BOOLEAN
COMMENT 'POL-IC-03: Incentive-compensation goals (core.ic_goal) may be viewed only by FIELD_SALES and COMP_ANALYST roles.'
RETURN is_account_group_member('FIELD_SALES') OR is_account_group_member('COMP_ANALYST');

ALTER TABLE pharma_demo.raw_3p.pathpt_lvl ALTER COLUMN `pat_key` DROP MASK;

ALTER TABLE pharma_demo.raw_3p.pathpt_lvl ALTER COLUMN `pat_key` SET MASK pharma_semantic.tools.gov_mask_pol_phi_02;

ALTER TABLE pharma_demo.core.ic_goal DROP ROW FILTER;

ALTER TABLE pharma_demo.core.ic_goal SET ROW FILTER pharma_semantic.tools.gov_filter_pol_ic_03 ON ();
