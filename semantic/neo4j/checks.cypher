// Count checks for the pharma knowledge layer, run by `pharma-neo check`.
// src/pharma_semantic/neo4j/checks.py compares these counts with the load plan
// and with the source tables. Labels and types are parameters, bound through
// dynamic labels and types, so the statement text never changes.

// name: count_label
CYPHER 25
MATCH (n:$($label))
RETURN count(n) AS count

// name: count_relationship
CYPHER 25
MATCH (:$($start))-[r:$($type)]->(:$($end))
RETURN count(r) AS count
