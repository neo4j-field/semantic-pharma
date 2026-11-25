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
