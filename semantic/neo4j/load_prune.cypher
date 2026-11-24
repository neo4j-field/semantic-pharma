// Batched, idempotent load statements for the pharma knowledge layer.
// Rendered from src/pharma_semantic/neo4j/model.py by `pharma-neo render`.
// Do not edit by hand. A test checks this file against the model.
// Each statement takes $rows. Nodes MERGE on their constrained key only.
// Concept and DataProduct MERGE on their stable id and SET their name, so a
// rename updates the node in place and keeps its relationships.
// Relationships MERGE between endpoints that are already bound.
// Each prune statement takes $keys, the plan's keys for its label, and deletes
// the nodes of that label the plan does not hold, with their relationships.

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
