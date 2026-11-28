// Batched, idempotent load statements for the pharma knowledge layer.
// Rendered from src/pharma_semantic/neo4j/model.py by `pharma-neo render`.
// Do not edit by hand. A test checks this file against the model.
// Each statement takes $rows. Nodes MERGE on their constrained key only.
// Concept and DataProduct MERGE on their stable id and SET their name, so a
// rename updates the node in place and keeps its relationships.
// Relationships MERGE between endpoints that are already bound.
// Each prune statement takes $keys, the plan's keys for its label, and deletes
// the nodes of that label the plan does not hold, with their relationships.

// name: rel_HAS_SCHEMA_Database_Schema
CYPHER 25
UNWIND $rows AS row
MATCH (a:Database {name: row.start})
MATCH (b:Schema {fqName: row.end})
MERGE (a)-[r:HAS_SCHEMA]->(b)
SET r += row.props

// name: rel_HAS_TABLE_Schema_Table
CYPHER 25
UNWIND $rows AS row
MATCH (a:Schema {fqName: row.start})
MATCH (b:Table {fqName: row.end})
MERGE (a)-[r:HAS_TABLE]->(b)
SET r += row.props

// name: rel_HAS_COLUMN_Table_Column
CYPHER 25
UNWIND $rows AS row
MATCH (a:Table {fqName: row.start})
MATCH (b:Column {fqName: row.end})
MERGE (a)-[r:HAS_COLUMN]->(b)
SET r += row.props

// name: rel_REPLACED_BY_Table_Table
CYPHER 25
UNWIND $rows AS row
MATCH (a:Table {fqName: row.start})
MATCH (b:Table {fqName: row.end})
MERGE (a)-[r:REPLACED_BY]->(b)
SET r += row.props

// name: rel_MEMBER_OF_Role_Team
CYPHER 25
UNWIND $rows AS row
MATCH (a:Role {name: row.start})
MATCH (b:Team {name: row.end})
MERGE (a)-[r:MEMBER_OF]->(b)
SET r += row.props

// name: rel_IN_STANDARD_StandardTerm_Standard
CYPHER 25
UNWIND $rows AS row
MATCH (a:StandardTerm {id: row.start})
MATCH (b:Standard {key: row.end})
MERGE (a)-[r:IN_STANDARD]->(b)
SET r += row.props

// name: rel_ALIGNED_WITH_Concept_StandardTerm
CYPHER 25
UNWIND $rows AS row
MATCH (a:Concept {id: row.start})
MATCH (b:StandardTerm {id: row.end})
MERGE (a)-[r:ALIGNED_WITH]->(b)
SET r += row.props

// name: rel_MAPPED_TO_Concept_Table
CYPHER 25
UNWIND $rows AS row
MATCH (a:Concept {id: row.start})
MATCH (b:Table {fqName: row.end})
MERGE (a)-[r:MAPPED_TO]->(b)
SET r += row.props

// name: rel_MAPPED_TO_Concept_Column
CYPHER 25
UNWIND $rows AS row
MATCH (a:Concept {id: row.start})
MATCH (b:Column {fqName: row.end})
MERGE (a)-[r:MAPPED_TO]->(b)
SET r += row.props

// name: rel_HAS_DATASET_SemanticModel_Table
CYPHER 25
UNWIND $rows AS row
MATCH (a:SemanticModel {name: row.start})
MATCH (b:Table {fqName: row.end})
MERGE (a)-[r:HAS_DATASET {name: row.merge}]->(b)
SET r += row.props

// name: rel_HAS_JOIN_SemanticModel_Join
CYPHER 25
UNWIND $rows AS row
MATCH (a:SemanticModel {name: row.start})
MATCH (b:Join {id: row.end})
MERGE (a)-[r:HAS_JOIN]->(b)
SET r += row.props

// name: rel_HAS_SOURCE_TABLE_Join_Table
CYPHER 25
UNWIND $rows AS row
MATCH (a:Join {id: row.start})
MATCH (b:Table {fqName: row.end})
MERGE (a)-[r:HAS_SOURCE_TABLE]->(b)
SET r += row.props

// name: rel_HAS_TARGET_TABLE_Join_Table
CYPHER 25
UNWIND $rows AS row
MATCH (a:Join {id: row.start})
MATCH (b:Table {fqName: row.end})
MERGE (a)-[r:HAS_TARGET_TABLE]->(b)
SET r += row.props

// name: rel_HAS_METRIC_SemanticModel_Metric
CYPHER 25
UNWIND $rows AS row
MATCH (a:SemanticModel {name: row.start})
MATCH (b:Metric {name: row.end})
MERGE (a)-[r:HAS_METRIC]->(b)
SET r += row.props

// name: rel_MEASURES_Metric_Concept
CYPHER 25
UNWIND $rows AS row
MATCH (a:Metric {name: row.start})
MATCH (b:Concept {id: row.end})
MERGE (a)-[r:MEASURES]->(b)
SET r += row.props

// name: rel_RATIFIED_BY_Metric_Team
CYPHER 25
UNWIND $rows AS row
MATCH (a:Metric {name: row.start})
MATCH (b:Team {name: row.end})
MERGE (a)-[r:RATIFIED_BY]->(b)
SET r += row.props

// name: rel_COMPUTED_FROM_Metric_Column
CYPHER 25
UNWIND $rows AS row
MATCH (a:Metric {name: row.start})
MATCH (b:Column {fqName: row.end})
MERGE (a)-[r:COMPUTED_FROM]->(b)
SET r += row.props

// name: rel_VARIANT_OF_Metric_Metric
CYPHER 25
UNWIND $rows AS row
MATCH (a:Metric {name: row.start})
MATCH (b:Metric {name: row.end})
MERGE (a)-[r:VARIANT_OF]->(b)
SET r += row.props

// name: rel_FROM_CONCEPT_JoinPath_Concept
CYPHER 25
UNWIND $rows AS row
MATCH (a:JoinPath {name: row.start})
MATCH (b:Concept {id: row.end})
MERGE (a)-[r:FROM_CONCEPT]->(b)
SET r += row.props

// name: rel_TO_CONCEPT_JoinPath_Concept
CYPHER 25
UNWIND $rows AS row
MATCH (a:JoinPath {name: row.start})
MATCH (b:Concept {id: row.end})
MERGE (a)-[r:TO_CONCEPT]->(b)
SET r += row.props

// name: rel_USES_COLUMN_JoinPath_Column
CYPHER 25
UNWIND $rows AS row
MATCH (a:JoinPath {name: row.start})
MATCH (b:Column {fqName: row.end})
MERGE (a)-[r:USES_COLUMN {ordinal: row.merge}]->(b)
SET r += row.props

// name: rel_OWNS_RULE_Team_BusinessRule
CYPHER 25
UNWIND $rows AS row
MATCH (a:Team {name: row.start})
MATCH (b:BusinessRule {id: row.end})
MERGE (a)-[r:OWNS_RULE]->(b)
SET r += row.props

// name: rel_APPLIES_TO_BusinessRule_Concept
CYPHER 25
UNWIND $rows AS row
MATCH (a:BusinessRule {id: row.start})
MATCH (b:Concept {id: row.end})
MERGE (a)-[r:APPLIES_TO]->(b)
SET r += row.props

// name: rel_OWNS_POLICY_Team_Policy
CYPHER 25
UNWIND $rows AS row
MATCH (a:Team {name: row.start})
MATCH (b:Policy {id: row.end})
MERGE (a)-[r:OWNS_POLICY]->(b)
SET r += row.props

// name: rel_RESTRICTS_Policy_Table
CYPHER 25
UNWIND $rows AS row
MATCH (a:Policy {id: row.start})
MATCH (b:Table {fqName: row.end})
MERGE (a)-[r:RESTRICTS]->(b)
SET r += row.props

// name: rel_RESTRICTS_Policy_Column
CYPHER 25
UNWIND $rows AS row
MATCH (a:Policy {id: row.start})
MATCH (b:Column {fqName: row.end})
MERGE (a)-[r:RESTRICTS]->(b)
SET r += row.props

// name: rel_APPLIES_TO_Policy_Role
CYPHER 25
UNWIND $rows AS row
MATCH (a:Policy {id: row.start})
MATCH (b:Role {name: row.end})
MERGE (a)-[r:APPLIES_TO]->(b)
SET r += row.props

// name: rel_PERMITS_Policy_Role
CYPHER 25
UNWIND $rows AS row
MATCH (a:Policy {id: row.start})
MATCH (b:Role {name: row.end})
MERGE (a)-[r:PERMITS]->(b)
SET r += row.props

// name: rel_OWNS_Team_DataProduct
CYPHER 25
UNWIND $rows AS row
MATCH (a:Team {name: row.start})
MATCH (b:DataProduct {id: row.end})
MERGE (a)-[r:OWNS]->(b)
SET r += row.props

// name: rel_INCLUDES_DataProduct_Table
CYPHER 25
UNWIND $rows AS row
MATCH (a:DataProduct {id: row.start})
MATCH (b:Table {fqName: row.end})
MERGE (a)-[r:INCLUDES]->(b)
SET r += row.props

// name: rel_REALIZES_DataProduct_Concept
CYPHER 25
UNWIND $rows AS row
MATCH (a:DataProduct {id: row.start})
MATCH (b:Concept {id: row.end})
MERGE (a)-[r:REALIZES]->(b)
SET r += row.props

// name: rel_PUBLISHES_Team_Report
CYPHER 25
UNWIND $rows AS row
MATCH (a:Team {name: row.start})
MATCH (b:Report {name: row.end})
MERGE (a)-[r:PUBLISHES]->(b)
SET r += row.props

// name: rel_READS_Report_Table
CYPHER 25
UNWIND $rows AS row
MATCH (a:Report {name: row.start})
MATCH (b:Table {fqName: row.end})
MERGE (a)-[r:READS]->(b)
SET r += row.props

// name: rel_HAS_METRIC_Report_Metric
CYPHER 25
UNWIND $rows AS row
MATCH (a:Report {name: row.start})
MATCH (b:Metric {name: row.end})
MERGE (a)-[r:HAS_METRIC]->(b)
SET r += row.props

// name: rel_READS_CertifiedQuery_Table
CYPHER 25
UNWIND $rows AS row
MATCH (a:CertifiedQuery {name: row.start})
MATCH (b:Table {fqName: row.end})
MERGE (a)-[r:READS]->(b)
SET r += row.props

// name: rel_HAS_ROW_ReferenceSet_ReferenceRow
CYPHER 25
UNWIND $rows AS row
MATCH (a:ReferenceSet {name: row.start})
MATCH (b:ReferenceRow {id: row.end})
MERGE (a)-[r:HAS_ROW]->(b)
SET r += row.props

// name: rel_GOVERNED_BY_ReferenceSet_BusinessRule
CYPHER 25
UNWIND $rows AS row
MATCH (a:ReferenceSet {name: row.start})
MATCH (b:BusinessRule {id: row.end})
MERGE (a)-[r:GOVERNED_BY]->(b)
SET r += row.props

// name: rel_SOURCED_FROM_ReferenceSet_Table
CYPHER 25
UNWIND $rows AS row
MATCH (a:ReferenceSet {name: row.start})
MATCH (b:Table {fqName: row.end})
MERGE (a)-[r:SOURCED_FROM]->(b)
SET r += row.props

// name: rel_APPROVED_SUBSTITUTE_MedicinalProduct_MedicinalProduct
CYPHER 25
UNWIND $rows AS row
MATCH (a:MedicinalProduct {name: row.start})
MATCH (b:MedicinalProduct {name: row.end})
MERGE (a)-[r:APPROVED_SUBSTITUTE]->(b)
SET r += row.props

// name: rel_MADE_BY_DecisionTrace_Role
CYPHER 25
UNWIND $rows AS row
MATCH (a:DecisionTrace {id: row.start})
MATCH (b:Role {name: row.end})
MERGE (a)-[r:MADE_BY]->(b)
SET r += row.props

// name: rel_HAS_STEP_DecisionTrace_SqlStep
CYPHER 25
UNWIND $rows AS row
MATCH (a:DecisionTrace {id: row.start})
MATCH (b:SqlStep {id: row.end})
MERGE (a)-[r:HAS_STEP]->(b)
SET r += row.props

// name: rel_USED_DecisionTrace_Table
CYPHER 25
UNWIND $rows AS row
MATCH (a:DecisionTrace {id: row.start})
MATCH (b:Table {fqName: row.end})
MERGE (a)-[r:USED]->(b)
SET r += row.props

// name: rel_USED_DecisionTrace_Concept
CYPHER 25
UNWIND $rows AS row
MATCH (a:DecisionTrace {id: row.start})
MATCH (b:Concept {id: row.end})
MERGE (a)-[r:USED]->(b)
SET r += row.props

// name: rel_USED_DecisionTrace_DataProduct
CYPHER 25
UNWIND $rows AS row
MATCH (a:DecisionTrace {id: row.start})
MATCH (b:DataProduct {id: row.end})
MERGE (a)-[r:USED]->(b)
SET r += row.props

// name: rel_USED_DecisionTrace_JoinPath
CYPHER 25
UNWIND $rows AS row
MATCH (a:DecisionTrace {id: row.start})
MATCH (b:JoinPath {name: row.end})
MERGE (a)-[r:USED]->(b)
SET r += row.props

// name: rel_USED_DecisionTrace_Metric
CYPHER 25
UNWIND $rows AS row
MATCH (a:DecisionTrace {id: row.start})
MATCH (b:Metric {name: row.end})
MERGE (a)-[r:USED]->(b)
SET r += row.props

// name: rel_concept_to_concept
// Concept-to-concept relationship types come from domain.yaml.
CYPHER 25
UNWIND $rows AS row
MATCH (a:Concept {id: row.start})
MATCH (b:Concept {id: row.end})
MERGE (a)-[:$(row.type)]->(b)
