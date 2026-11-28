// Reads behind the C4 layer snapshot, run by `pharma-neo snapshot`.
// src/pharma_semantic/neo4j/snapshot.py turns the rows into a sorted Cypher
// export and hashes it. Labels, types and key names are parameters.

// name: snapshot_nodes
CYPHER 25
MATCH (n:$($label))
RETURN properties(n) AS props

// name: snapshot_relationships
// Every relationship between two managed nodes, except concept to concept.
// $keys maps each managed label to its key property.
CYPHER 25
MATCH (a)-[r]->(b)
WHERE NOT (a:Concept AND b:Concept)
WITH a, r, b,
  [l IN labels(a) WHERE l IN keys($keys)][0] AS startLabel,
  [l IN labels(b) WHERE l IN keys($keys)][0] AS endLabel
WHERE startLabel IS NOT NULL AND endLabel IS NOT NULL
RETURN startLabel, endLabel, type(r) AS type,
  a[$keys[startLabel]] AS source, b[$keys[endLabel]] AS target,
  properties(r) AS props

// name: snapshot_concept_relationships
CYPHER 25
MATCH (a:Concept)-[r]->(b:Concept)
RETURN a.id AS source, type(r) AS relType, b.id AS target
