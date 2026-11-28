// Batched, idempotent load statements for the pharma knowledge layer.
// There is one statement per key property name, or per pair of them for a
// relationship. src/pharma_semantic/neo4j/build.py picks the statement from the
// label-to-key map in model.py and writes the labels into the $($label), $($start)
// and $($end) slots, taking them only from that map. The type is a parameter.
// Each node and relationship statement takes $rows. Nodes MERGE on their
// constrained key only. Concept and DataProduct MERGE on their stable id and SET
// their name, so a rename updates the node in place and keeps its relationships.
// Relationships MERGE between endpoints that are already bound by label and key.
// Each prune statement takes $keys, the plan's keys for its label, and deletes
// the nodes of that label the plan does not hold, with their relationships.

// name: node_name
CYPHER 25
UNWIND $rows AS row
MERGE (n:$($label) {name: row.key})
SET n += row.props

// name: node_fqName
CYPHER 25
UNWIND $rows AS row
MERGE (n:$($label) {fqName: row.key})
SET n += row.props

// name: node_key
CYPHER 25
UNWIND $rows AS row
MERGE (n:$($label) {key: row.key})
SET n += row.props

// name: node_id
CYPHER 25
UNWIND $rows AS row
MERGE (n:$($label) {id: row.key})
SET n += row.props

// name: node_accountId
CYPHER 25
UNWIND $rows AS row
MERGE (n:$($label) {accountId: row.key})
SET n += row.props

// name: node_code
CYPHER 25
UNWIND $rows AS row
MERGE (n:$($label) {code: row.key})
SET n += row.props

// name: rel_name_name
CYPHER 25
UNWIND $rows AS row
MATCH (a:$($start) {name: row.start})
MATCH (b:$($end) {name: row.end})
MERGE (a)-[r:$($type)]->(b)
SET r += row.props

// name: rel_name_fqName
CYPHER 25
UNWIND $rows AS row
MATCH (a:$($start) {name: row.start})
MATCH (b:$($end) {fqName: row.end})
MERGE (a)-[r:$($type)]->(b)
SET r += row.props

// name: rel_name_id
CYPHER 25
UNWIND $rows AS row
MATCH (a:$($start) {name: row.start})
MATCH (b:$($end) {id: row.end})
MERGE (a)-[r:$($type)]->(b)
SET r += row.props

// name: rel_fqName_fqName
CYPHER 25
UNWIND $rows AS row
MATCH (a:$($start) {fqName: row.start})
MATCH (b:$($end) {fqName: row.end})
MERGE (a)-[r:$($type)]->(b)
SET r += row.props

// name: rel_id_name
CYPHER 25
UNWIND $rows AS row
MATCH (a:$($start) {id: row.start})
MATCH (b:$($end) {name: row.end})
MERGE (a)-[r:$($type)]->(b)
SET r += row.props

// name: rel_id_fqName
CYPHER 25
UNWIND $rows AS row
MATCH (a:$($start) {id: row.start})
MATCH (b:$($end) {fqName: row.end})
MERGE (a)-[r:$($type)]->(b)
SET r += row.props

// name: rel_id_key
CYPHER 25
UNWIND $rows AS row
MATCH (a:$($start) {id: row.start})
MATCH (b:$($end) {key: row.end})
MERGE (a)-[r:$($type)]->(b)
SET r += row.props

// name: rel_id_id
CYPHER 25
UNWIND $rows AS row
MATCH (a:$($start) {id: row.start})
MATCH (b:$($end) {id: row.end})
MERGE (a)-[r:$($type)]->(b)
SET r += row.props

// name: rel_name_fqName_by_name
// A semantic model's datasets: one relationship per dataset name.
CYPHER 25
UNWIND $rows AS row
MATCH (a:$($start) {name: row.start})
MATCH (b:$($end) {fqName: row.end})
MERGE (a)-[r:$($type) {name: row.merge}]->(b)
SET r += row.props

// name: rel_name_fqName_by_ordinal
// A join path's columns: one relationship per step ordinal.
CYPHER 25
UNWIND $rows AS row
MATCH (a:$($start) {name: row.start})
MATCH (b:$($end) {fqName: row.end})
MERGE (a)-[r:$($type) {ordinal: row.merge}]->(b)
SET r += row.props

// name: rel_concept_to_concept
// Concept-to-concept relationship types come from domain.yaml, one per row.
CYPHER 25
UNWIND $rows AS row
MATCH (a:Concept {id: row.start})
MATCH (b:Concept {id: row.end})
MERGE (a)-[:$(row.type)]->(b)

// name: prune_name
CYPHER 25
MATCH (n:$($label))
WHERE n.name IS NULL OR NOT n.name IN $keys
DETACH DELETE n

// name: prune_fqName
CYPHER 25
MATCH (n:$($label))
WHERE n.fqName IS NULL OR NOT n.fqName IN $keys
DETACH DELETE n

// name: prune_key
CYPHER 25
MATCH (n:$($label))
WHERE n.key IS NULL OR NOT n.key IN $keys
DETACH DELETE n

// name: prune_id
CYPHER 25
MATCH (n:$($label))
WHERE n.id IS NULL OR NOT n.id IN $keys
DETACH DELETE n

// name: prune_accountId
CYPHER 25
MATCH (n:$($label))
WHERE n.accountId IS NULL OR NOT n.accountId IN $keys
DETACH DELETE n

// name: prune_code
CYPHER 25
MATCH (n:$($label))
WHERE n.code IS NULL OR NOT n.code IN $keys
DETACH DELETE n
