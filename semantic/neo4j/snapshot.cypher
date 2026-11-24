// Reads behind the C4 layer snapshot, run by `pharma-neo snapshot`.
// src/pharma_semantic/neo4j/snapshot.py turns the rows into a sorted Cypher
// export and hashes it. Labels, types and key names are parameters.

// name: snapshot_nodes
CYPHER 25
MATCH (n:$($label))
RETURN properties(n) AS props

// name: snapshot_relationships
CYPHER 25
MATCH (a:$($start))-[r:$($type)]->(b:$($end))
RETURN a[$startKey] AS source, b[$endKey] AS target, properties(r) AS props

// name: snapshot_concept_relationships
CYPHER 25
MATCH (a:Concept)-[r]->(b:Concept)
RETURN a.name AS source, type(r) AS relType, b.name AS target
