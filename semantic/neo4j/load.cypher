// Batched, idempotent load statements for the pharma knowledge layer.
// Rendered from src/pharma_semantic/neo4j/model.py by `pharma-neo render`.
// Do not edit by hand. A test checks this file against the model.
// Each statement takes $rows. Nodes MERGE on their constrained key only.
// Concept and DataProduct MERGE on their stable id and SET their name, so a
// rename updates the node in place and keeps its relationships.
// Relationships MERGE between endpoints that are already bound.
// Each prune statement takes $keys, the plan's keys for its label, and deletes
// the nodes of that label the plan does not hold, with their relationships.

// name: node_Layer
CYPHER 25
UNWIND $rows AS row
MERGE (n:Layer {name: row.key})
SET n += row.props

// name: node_Database
CYPHER 25
UNWIND $rows AS row
MERGE (n:Database {name: row.key})
SET n += row.props

// name: node_Schema
CYPHER 25
UNWIND $rows AS row
MERGE (n:Schema {fqName: row.key})
SET n += row.props

// name: node_Table
CYPHER 25
UNWIND $rows AS row
MERGE (n:Table {fqName: row.key})
SET n += row.props

// name: node_Column
CYPHER 25
UNWIND $rows AS row
MERGE (n:Column {fqName: row.key})
SET n += row.props

// name: node_Team
CYPHER 25
UNWIND $rows AS row
MERGE (n:Team {name: row.key})
SET n += row.props

// name: node_Role
CYPHER 25
UNWIND $rows AS row
MERGE (n:Role {name: row.key})
SET n += row.props

// name: node_Standard
CYPHER 25
UNWIND $rows AS row
MERGE (n:Standard {key: row.key})
SET n += row.props

// name: node_StandardTerm
CYPHER 25
UNWIND $rows AS row
MERGE (n:StandardTerm {id: row.key})
SET n += row.props

// name: node_Concept
CYPHER 25
UNWIND $rows AS row
MERGE (n:Concept {id: row.key})
SET n += row.props

// name: node_SemanticModel
CYPHER 25
UNWIND $rows AS row
MERGE (n:SemanticModel {name: row.key})
SET n += row.props

// name: node_Join
CYPHER 25
UNWIND $rows AS row
MERGE (n:Join {id: row.key})
SET n += row.props

// name: node_Metric
CYPHER 25
UNWIND $rows AS row
MERGE (n:Metric {name: row.key})
SET n += row.props

// name: node_JoinPath
CYPHER 25
UNWIND $rows AS row
MERGE (n:JoinPath {name: row.key})
SET n += row.props

// name: node_BusinessRule
CYPHER 25
UNWIND $rows AS row
MERGE (n:BusinessRule {id: row.key})
SET n += row.props

// name: node_Policy
CYPHER 25
UNWIND $rows AS row
MERGE (n:Policy {id: row.key})
SET n += row.props

// name: node_DataProduct
CYPHER 25
UNWIND $rows AS row
MERGE (n:DataProduct {id: row.key})
SET n += row.props

// name: node_Report
CYPHER 25
UNWIND $rows AS row
MERGE (n:Report {name: row.key})
SET n += row.props

// name: node_ReferenceSet
CYPHER 25
UNWIND $rows AS row
MERGE (n:ReferenceSet {name: row.key})
SET n += row.props

// name: node_ReferenceRow
CYPHER 25
UNWIND $rows AS row
MERGE (n:ReferenceRow {id: row.key})
SET n += row.props

// name: node_SupplyContract
CYPHER 25
UNWIND $rows AS row
MERGE (n:SupplyContract {accountId: row.key})
SET n += row.props

// name: node_State
CYPHER 25
UNWIND $rows AS row
MERGE (n:State {code: row.key})
SET n += row.props

// name: node_LeadTime
CYPHER 25
UNWIND $rows AS row
MERGE (n:LeadTime {id: row.key})
SET n += row.props

// name: node_DecisionTrace
CYPHER 25
UNWIND $rows AS row
MERGE (n:DecisionTrace {id: row.key})
SET n += row.props

// name: node_SqlStep
CYPHER 25
UNWIND $rows AS row
MERGE (n:SqlStep {id: row.key})
SET n += row.props

// name: node_Material
CYPHER 25
UNWIND $rows AS row
MERGE (n:Material {id: row.key})
SET n += row.props

// name: node_Supplier
CYPHER 25
UNWIND $rows AS row
MERGE (n:Supplier {id: row.key})
SET n += row.props

// name: node_Plant
CYPHER 25
UNWIND $rows AS row
MERGE (n:Plant {id: row.key})
SET n += row.props

// name: node_DistributionCenter
CYPHER 25
UNWIND $rows AS row
MERGE (n:DistributionCenter {id: row.key})
SET n += row.props

// name: node_Wholesaler
CYPHER 25
UNWIND $rows AS row
MERGE (n:Wholesaler {id: row.key})
SET n += row.props

// name: node_PackagedProduct
CYPHER 25
UNWIND $rows AS row
MERGE (n:PackagedProduct {ndc11: row.key})
SET n += row.props

// name: node_MedicinalProduct
CYPHER 25
UNWIND $rows AS row
MERGE (n:MedicinalProduct {name: row.key})
SET n += row.props

// name: node_TherapeuticMarket
CYPHER 25
UNWIND $rows AS row
MERGE (n:TherapeuticMarket {name: row.key})
SET n += row.props

// name: node_Channel
CYPHER 25
UNWIND $rows AS row
MERGE (n:Channel {code: row.key})
SET n += row.props

// name: node_CoverageTier
CYPHER 25
UNWIND $rows AS row
MERGE (n:CoverageTier {code: row.key})
SET n += row.props

// name: node_RejectCode
CYPHER 25
UNWIND $rows AS row
MERGE (n:RejectCode {code: row.key})
SET n += row.props

// name: node_RejectGroup
CYPHER 25
UNWIND $rows AS row
MERGE (n:RejectGroup {name: row.key})
SET n += row.props

// name: node_Territory
CYPHER 25
UNWIND $rows AS row
MERGE (n:Territory {id: row.key})
SET n += row.props

// name: node_District
CYPHER 25
UNWIND $rows AS row
MERGE (n:District {id: row.key})
SET n += row.props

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

// name: rel_SERVES_STATE_DistributionCenter_State
CYPHER 25
UNWIND $rows AS row
MATCH (a:DistributionCenter {id: row.start})
MATCH (b:State {code: row.end})
MERGE (a)-[r:SERVES_STATE]->(b)
SET r += row.props

// name: rel_HAS_LEAD_TIME_Material_LeadTime
CYPHER 25
UNWIND $rows AS row
MATCH (a:Material {id: row.start})
MATCH (b:LeadTime {id: row.end})
MERGE (a)-[r:HAS_LEAD_TIME]->(b)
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

// name: rel_SUPPLIES_Supplier_Material
CYPHER 25
UNWIND $rows AS row
MATCH (a:Supplier {id: row.start})
MATCH (b:Material {id: row.end})
MERGE (a)-[r:SUPPLIES]->(b)
SET r += row.props

// name: rel_MAKES_Plant_Material
CYPHER 25
UNWIND $rows AS row
MATCH (a:Plant {id: row.start})
MATCH (b:Material {id: row.end})
MERGE (a)-[r:MAKES]->(b)
SET r += row.props

// name: rel_COMPONENT_OF_Material_Material
CYPHER 25
UNWIND $rows AS row
MATCH (a:Material {id: row.start})
MATCH (b:Material {id: row.end})
MERGE (a)-[r:COMPONENT_OF {effFrom: row.merge}]->(b)
SET r += row.props

// name: rel_WAS_COMPONENT_OF_Material_Material
CYPHER 25
UNWIND $rows AS row
MATCH (a:Material {id: row.start})
MATCH (b:Material {id: row.end})
MERGE (a)-[r:WAS_COMPONENT_OF {effFrom: row.merge}]->(b)
SET r += row.props

// name: rel_STOCKS_DistributionCenter_Material
CYPHER 25
UNWIND $rows AS row
MATCH (a:DistributionCenter {id: row.start})
MATCH (b:Material {id: row.end})
MERGE (a)-[r:STOCKS]->(b)
SET r += row.props

// name: rel_SHIPS_TO_DistributionCenter_Wholesaler
CYPHER 25
UNWIND $rows AS row
MATCH (a:DistributionCenter {id: row.start})
MATCH (b:Wholesaler {id: row.end})
MERGE (a)-[r:SHIPS_TO]->(b)
SET r += row.props

// name: rel_IS_PACKAGED_AS_Material_PackagedProduct
CYPHER 25
UNWIND $rows AS row
MATCH (a:Material {id: row.start})
MATCH (b:PackagedProduct {ndc11: row.end})
MERGE (a)-[r:IS_PACKAGED_AS]->(b)
SET r += row.props

// name: rel_PACKAGES_PackagedProduct_MedicinalProduct
CYPHER 25
UNWIND $rows AS row
MATCH (a:PackagedProduct {ndc11: row.start})
MATCH (b:MedicinalProduct {name: row.end})
MERGE (a)-[r:PACKAGES]->(b)
SET r += row.props

// name: rel_IN_MARKET_PackagedProduct_TherapeuticMarket
CYPHER 25
UNWIND $rows AS row
MATCH (a:PackagedProduct {ndc11: row.start})
MATCH (b:TherapeuticMarket {name: row.end})
MERGE (a)-[r:IN_MARKET {effFrom: row.merge}]->(b)
SET r += row.props

// name: rel_IN_GROUP_RejectCode_RejectGroup
CYPHER 25
UNWIND $rows AS row
MATCH (a:RejectCode {code: row.start})
MATCH (b:RejectGroup {name: row.end})
MERGE (a)-[r:IN_GROUP]->(b)
SET r += row.props

// name: rel_IN_DISTRICT_Territory_District
CYPHER 25
UNWIND $rows AS row
MATCH (a:Territory {id: row.start})
MATCH (b:District {id: row.end})
MERGE (a)-[r:IN_DISTRICT]->(b)
SET r += row.props

// name: rel_concept_to_concept
// Concept-to-concept relationship types come from domain.yaml.
CYPHER 25
UNWIND $rows AS row
MATCH (a:Concept {id: row.start})
MATCH (b:Concept {id: row.end})
MERGE (a)-[:$(row.type)]->(b)

// name: prune_Layer
CYPHER 25
MATCH (n:Layer)
WHERE n.name IS NULL OR NOT n.name IN $keys
DETACH DELETE n

// name: prune_Database
CYPHER 25
MATCH (n:Database)
WHERE n.name IS NULL OR NOT n.name IN $keys
DETACH DELETE n

// name: prune_Schema
CYPHER 25
MATCH (n:Schema)
WHERE n.fqName IS NULL OR NOT n.fqName IN $keys
DETACH DELETE n

// name: prune_Table
CYPHER 25
MATCH (n:Table)
WHERE n.fqName IS NULL OR NOT n.fqName IN $keys
DETACH DELETE n

// name: prune_Column
CYPHER 25
MATCH (n:Column)
WHERE n.fqName IS NULL OR NOT n.fqName IN $keys
DETACH DELETE n

// name: prune_Team
CYPHER 25
MATCH (n:Team)
WHERE n.name IS NULL OR NOT n.name IN $keys
DETACH DELETE n

// name: prune_Role
CYPHER 25
MATCH (n:Role)
WHERE n.name IS NULL OR NOT n.name IN $keys
DETACH DELETE n

// name: prune_Standard
CYPHER 25
MATCH (n:Standard)
WHERE n.key IS NULL OR NOT n.key IN $keys
DETACH DELETE n

// name: prune_StandardTerm
CYPHER 25
MATCH (n:StandardTerm)
WHERE n.id IS NULL OR NOT n.id IN $keys
DETACH DELETE n

// name: prune_Concept
CYPHER 25
MATCH (n:Concept)
WHERE n.id IS NULL OR NOT n.id IN $keys
DETACH DELETE n

// name: prune_SemanticModel
CYPHER 25
MATCH (n:SemanticModel)
WHERE n.name IS NULL OR NOT n.name IN $keys
DETACH DELETE n

// name: prune_Join
CYPHER 25
MATCH (n:Join)
WHERE n.id IS NULL OR NOT n.id IN $keys
DETACH DELETE n

// name: prune_Metric
CYPHER 25
MATCH (n:Metric)
WHERE n.name IS NULL OR NOT n.name IN $keys
DETACH DELETE n

// name: prune_JoinPath
CYPHER 25
MATCH (n:JoinPath)
WHERE n.name IS NULL OR NOT n.name IN $keys
DETACH DELETE n

// name: prune_BusinessRule
CYPHER 25
MATCH (n:BusinessRule)
WHERE n.id IS NULL OR NOT n.id IN $keys
DETACH DELETE n

// name: prune_Policy
CYPHER 25
MATCH (n:Policy)
WHERE n.id IS NULL OR NOT n.id IN $keys
DETACH DELETE n

// name: prune_DataProduct
CYPHER 25
MATCH (n:DataProduct)
WHERE n.id IS NULL OR NOT n.id IN $keys
DETACH DELETE n

// name: prune_Report
CYPHER 25
MATCH (n:Report)
WHERE n.name IS NULL OR NOT n.name IN $keys
DETACH DELETE n

// name: prune_ReferenceSet
CYPHER 25
MATCH (n:ReferenceSet)
WHERE n.name IS NULL OR NOT n.name IN $keys
DETACH DELETE n

// name: prune_ReferenceRow
CYPHER 25
MATCH (n:ReferenceRow)
WHERE n.id IS NULL OR NOT n.id IN $keys
DETACH DELETE n

// name: prune_SupplyContract
CYPHER 25
MATCH (n:SupplyContract)
WHERE n.accountId IS NULL OR NOT n.accountId IN $keys
DETACH DELETE n

// name: prune_State
CYPHER 25
MATCH (n:State)
WHERE n.code IS NULL OR NOT n.code IN $keys
DETACH DELETE n

// name: prune_LeadTime
CYPHER 25
MATCH (n:LeadTime)
WHERE n.id IS NULL OR NOT n.id IN $keys
DETACH DELETE n

// name: prune_DecisionTrace
CYPHER 25
MATCH (n:DecisionTrace)
WHERE n.id IS NULL OR NOT n.id IN $keys
DETACH DELETE n

// name: prune_SqlStep
CYPHER 25
MATCH (n:SqlStep)
WHERE n.id IS NULL OR NOT n.id IN $keys
DETACH DELETE n

// name: prune_Material
CYPHER 25
MATCH (n:Material)
WHERE n.id IS NULL OR NOT n.id IN $keys
DETACH DELETE n

// name: prune_Supplier
CYPHER 25
MATCH (n:Supplier)
WHERE n.id IS NULL OR NOT n.id IN $keys
DETACH DELETE n

// name: prune_Plant
CYPHER 25
MATCH (n:Plant)
WHERE n.id IS NULL OR NOT n.id IN $keys
DETACH DELETE n

// name: prune_DistributionCenter
CYPHER 25
MATCH (n:DistributionCenter)
WHERE n.id IS NULL OR NOT n.id IN $keys
DETACH DELETE n

// name: prune_Wholesaler
CYPHER 25
MATCH (n:Wholesaler)
WHERE n.id IS NULL OR NOT n.id IN $keys
DETACH DELETE n

// name: prune_PackagedProduct
CYPHER 25
MATCH (n:PackagedProduct)
WHERE n.ndc11 IS NULL OR NOT n.ndc11 IN $keys
DETACH DELETE n

// name: prune_MedicinalProduct
CYPHER 25
MATCH (n:MedicinalProduct)
WHERE n.name IS NULL OR NOT n.name IN $keys
DETACH DELETE n

// name: prune_TherapeuticMarket
CYPHER 25
MATCH (n:TherapeuticMarket)
WHERE n.name IS NULL OR NOT n.name IN $keys
DETACH DELETE n

// name: prune_Channel
CYPHER 25
MATCH (n:Channel)
WHERE n.code IS NULL OR NOT n.code IN $keys
DETACH DELETE n

// name: prune_CoverageTier
CYPHER 25
MATCH (n:CoverageTier)
WHERE n.code IS NULL OR NOT n.code IN $keys
DETACH DELETE n

// name: prune_RejectCode
CYPHER 25
MATCH (n:RejectCode)
WHERE n.code IS NULL OR NOT n.code IN $keys
DETACH DELETE n

// name: prune_RejectGroup
CYPHER 25
MATCH (n:RejectGroup)
WHERE n.name IS NULL OR NOT n.name IN $keys
DETACH DELETE n

// name: prune_Territory
CYPHER 25
MATCH (n:Territory)
WHERE n.id IS NULL OR NOT n.id IN $keys
DETACH DELETE n

// name: prune_District
CYPHER 25
MATCH (n:District)
WHERE n.id IS NULL OR NOT n.id IN $keys
DETACH DELETE n
