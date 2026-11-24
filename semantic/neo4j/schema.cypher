// Constraints and indexes for the pharma knowledge layer.
// Rendered from src/pharma_semantic/neo4j/model.py by `pharma-neo render`.
// Do not edit by hand. A test checks this file against the model.
// Every node label has one key property with a uniqueness constraint.
// Concept and DataProduct are keyed by their stable id. Their names are unique too.
// The drop statements come first. They remove constraint names that older schemas
// created, so a database built before the id keys gets the current constraints.

// name: drop_constraint_concept_name_key
CYPHER 25
DROP CONSTRAINT concept_name_key IF EXISTS

// name: drop_constraint_data_product_name_key
CYPHER 25
DROP CONSTRAINT data_product_name_key IF EXISTS

// name: drop_constraint_concept_id_unique
CYPHER 25
DROP CONSTRAINT concept_id_unique IF EXISTS

// name: drop_constraint_data_product_id_unique
CYPHER 25
DROP CONSTRAINT data_product_id_unique IF EXISTS

// name: constraint_layer_name_key
CYPHER 25
CREATE CONSTRAINT layer_name_key IF NOT EXISTS
FOR (n:Layer) REQUIRE n.name IS UNIQUE

// name: constraint_database_name_key
CYPHER 25
CREATE CONSTRAINT database_name_key IF NOT EXISTS
FOR (n:Database) REQUIRE n.name IS UNIQUE

// name: constraint_schema_fq_name_key
CYPHER 25
CREATE CONSTRAINT schema_fq_name_key IF NOT EXISTS
FOR (n:Schema) REQUIRE n.fqName IS UNIQUE

// name: constraint_table_fq_name_key
CYPHER 25
CREATE CONSTRAINT table_fq_name_key IF NOT EXISTS
FOR (n:Table) REQUIRE n.fqName IS UNIQUE

// name: constraint_column_fq_name_key
CYPHER 25
CREATE CONSTRAINT column_fq_name_key IF NOT EXISTS
FOR (n:Column) REQUIRE n.fqName IS UNIQUE

// name: constraint_team_name_key
CYPHER 25
CREATE CONSTRAINT team_name_key IF NOT EXISTS
FOR (n:Team) REQUIRE n.name IS UNIQUE

// name: constraint_role_name_key
CYPHER 25
CREATE CONSTRAINT role_name_key IF NOT EXISTS
FOR (n:Role) REQUIRE n.name IS UNIQUE

// name: constraint_standard_key_key
CYPHER 25
CREATE CONSTRAINT standard_key_key IF NOT EXISTS
FOR (n:Standard) REQUIRE n.key IS UNIQUE

// name: constraint_standard_term_id_key
CYPHER 25
CREATE CONSTRAINT standard_term_id_key IF NOT EXISTS
FOR (n:StandardTerm) REQUIRE n.id IS UNIQUE

// name: constraint_concept_id_key
CYPHER 25
CREATE CONSTRAINT concept_id_key IF NOT EXISTS
FOR (n:Concept) REQUIRE n.id IS UNIQUE

// name: constraint_semantic_model_name_key
CYPHER 25
CREATE CONSTRAINT semantic_model_name_key IF NOT EXISTS
FOR (n:SemanticModel) REQUIRE n.name IS UNIQUE

// name: constraint_join_id_key
CYPHER 25
CREATE CONSTRAINT join_id_key IF NOT EXISTS
FOR (n:Join) REQUIRE n.id IS UNIQUE

// name: constraint_metric_name_key
CYPHER 25
CREATE CONSTRAINT metric_name_key IF NOT EXISTS
FOR (n:Metric) REQUIRE n.name IS UNIQUE

// name: constraint_join_path_name_key
CYPHER 25
CREATE CONSTRAINT join_path_name_key IF NOT EXISTS
FOR (n:JoinPath) REQUIRE n.name IS UNIQUE

// name: constraint_business_rule_id_key
CYPHER 25
CREATE CONSTRAINT business_rule_id_key IF NOT EXISTS
FOR (n:BusinessRule) REQUIRE n.id IS UNIQUE

// name: constraint_policy_id_key
CYPHER 25
CREATE CONSTRAINT policy_id_key IF NOT EXISTS
FOR (n:Policy) REQUIRE n.id IS UNIQUE

// name: constraint_data_product_id_key
CYPHER 25
CREATE CONSTRAINT data_product_id_key IF NOT EXISTS
FOR (n:DataProduct) REQUIRE n.id IS UNIQUE

// name: constraint_report_name_key
CYPHER 25
CREATE CONSTRAINT report_name_key IF NOT EXISTS
FOR (n:Report) REQUIRE n.name IS UNIQUE

// name: constraint_reference_set_name_key
CYPHER 25
CREATE CONSTRAINT reference_set_name_key IF NOT EXISTS
FOR (n:ReferenceSet) REQUIRE n.name IS UNIQUE

// name: constraint_reference_row_id_key
CYPHER 25
CREATE CONSTRAINT reference_row_id_key IF NOT EXISTS
FOR (n:ReferenceRow) REQUIRE n.id IS UNIQUE

// name: constraint_supply_contract_account_id_key
CYPHER 25
CREATE CONSTRAINT supply_contract_account_id_key IF NOT EXISTS
FOR (n:SupplyContract) REQUIRE n.accountId IS UNIQUE

// name: constraint_state_code_key
CYPHER 25
CREATE CONSTRAINT state_code_key IF NOT EXISTS
FOR (n:State) REQUIRE n.code IS UNIQUE

// name: constraint_lead_time_id_key
CYPHER 25
CREATE CONSTRAINT lead_time_id_key IF NOT EXISTS
FOR (n:LeadTime) REQUIRE n.id IS UNIQUE

// name: constraint_decision_trace_id_key
CYPHER 25
CREATE CONSTRAINT decision_trace_id_key IF NOT EXISTS
FOR (n:DecisionTrace) REQUIRE n.id IS UNIQUE

// name: constraint_sql_step_id_key
CYPHER 25
CREATE CONSTRAINT sql_step_id_key IF NOT EXISTS
FOR (n:SqlStep) REQUIRE n.id IS UNIQUE

// name: constraint_material_id_key
CYPHER 25
CREATE CONSTRAINT material_id_key IF NOT EXISTS
FOR (n:Material) REQUIRE n.id IS UNIQUE

// name: constraint_supplier_id_key
CYPHER 25
CREATE CONSTRAINT supplier_id_key IF NOT EXISTS
FOR (n:Supplier) REQUIRE n.id IS UNIQUE

// name: constraint_plant_id_key
CYPHER 25
CREATE CONSTRAINT plant_id_key IF NOT EXISTS
FOR (n:Plant) REQUIRE n.id IS UNIQUE

// name: constraint_distribution_center_id_key
CYPHER 25
CREATE CONSTRAINT distribution_center_id_key IF NOT EXISTS
FOR (n:DistributionCenter) REQUIRE n.id IS UNIQUE

// name: constraint_wholesaler_id_key
CYPHER 25
CREATE CONSTRAINT wholesaler_id_key IF NOT EXISTS
FOR (n:Wholesaler) REQUIRE n.id IS UNIQUE

// name: constraint_packaged_product_ndc11_key
CYPHER 25
CREATE CONSTRAINT packaged_product_ndc11_key IF NOT EXISTS
FOR (n:PackagedProduct) REQUIRE n.ndc11 IS UNIQUE

// name: constraint_medicinal_product_name_key
CYPHER 25
CREATE CONSTRAINT medicinal_product_name_key IF NOT EXISTS
FOR (n:MedicinalProduct) REQUIRE n.name IS UNIQUE

// name: constraint_therapeutic_market_name_key
CYPHER 25
CREATE CONSTRAINT therapeutic_market_name_key IF NOT EXISTS
FOR (n:TherapeuticMarket) REQUIRE n.name IS UNIQUE

// name: constraint_channel_code_key
CYPHER 25
CREATE CONSTRAINT channel_code_key IF NOT EXISTS
FOR (n:Channel) REQUIRE n.code IS UNIQUE

// name: constraint_coverage_tier_code_key
CYPHER 25
CREATE CONSTRAINT coverage_tier_code_key IF NOT EXISTS
FOR (n:CoverageTier) REQUIRE n.code IS UNIQUE

// name: constraint_reject_code_code_key
CYPHER 25
CREATE CONSTRAINT reject_code_code_key IF NOT EXISTS
FOR (n:RejectCode) REQUIRE n.code IS UNIQUE

// name: constraint_reject_group_name_key
CYPHER 25
CREATE CONSTRAINT reject_group_name_key IF NOT EXISTS
FOR (n:RejectGroup) REQUIRE n.name IS UNIQUE

// name: constraint_territory_id_key
CYPHER 25
CREATE CONSTRAINT territory_id_key IF NOT EXISTS
FOR (n:Territory) REQUIRE n.id IS UNIQUE

// name: constraint_district_id_key
CYPHER 25
CREATE CONSTRAINT district_id_key IF NOT EXISTS
FOR (n:District) REQUIRE n.id IS UNIQUE

// name: constraint_concept_name_unique
CYPHER 25
CREATE CONSTRAINT concept_name_unique IF NOT EXISTS
FOR (n:Concept) REQUIRE n.name IS UNIQUE

// name: constraint_data_product_name_unique
CYPHER 25
CREATE CONSTRAINT data_product_name_unique IF NOT EXISTS
FOR (n:DataProduct) REQUIRE n.name IS UNIQUE

// name: index_material_type_index
CYPHER 25
CREATE INDEX material_type_index IF NOT EXISTS
FOR (n:Material) ON (n.type)

// name: index_lead_time_material_typ_index
CYPHER 25
CREATE INDEX lead_time_material_typ_index IF NOT EXISTS
FOR (n:LeadTime) ON (n.materialTyp)

// name: index_table_platform_index
CYPHER 25
CREATE INDEX table_platform_index IF NOT EXISTS
FOR (n:Table) ON (n.platform)

// name: index_reference_row_set_index
CYPHER 25
CREATE INDEX reference_row_set_index IF NOT EXISTS
FOR (n:ReferenceRow) ON (n.set)
