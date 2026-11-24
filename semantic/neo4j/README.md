# Neo4j knowledge layer

This folder holds the Cypher files of the arm N layer. `pharma-neo render` writes `schema.cypher` and `load.cypher` from `src/pharma_semantic/neo4j/model.py`. Do not edit those two files by hand. `tools.cypher`, `checks.cypher` and `snapshot.cypher` are written by hand.

## Keys and unique names

- **Keys:** Concept and DataProduct nodes are keyed by their stable `id` from the shared knowledge. The load MERGEs on the id and sets the name. A rename therefore updates the node in place and keeps its relationships.
- **Unique names:** The schema also makes `name` unique on both labels. `pharma-knowledge validate` rejects two concepts or two data products that share a name.
- **Older databases:** The schema step first drops the constraint names that earlier schemas created, then creates the current ones. A database built before the id keys therefore ends up with the current constraints.

## Name swaps need a rebuild from empty

A rename is safe when the new name is free. A swap is different. Suppose two concepts trade names in the knowledge. The load sets the first concept's new name while the second concept still holds it. The unique name constraint then fails mid-load, and the build stops.

The same failure can happen when one entry takes a name that another entry gives up in the same change. Whether it fails depends on the load order.

`pharma-neo build` has no reset flag. Its options are `--data`, `--manifest`, `--knowledge`, `--batch-size` and `--dry-run`. Its prune step removes nodes whose ids left the knowledge, but both swapped ids are still there. To load a swap, empty the graph first, then build again:

```bash
neo4j-cli query "MATCH (n) DETACH DELETE n" --credential semantic-pharma-aura --rw
uv run pharma-neo build
uv run pharma-neo check
```

The first command is the wipe step of the Aura runbook, `docs/runbooks/neo4j-aura.md`. It deletes every node and relationship. The constraints and indexes stay, and the next build reuses them. Load the connection settings for `pharma-neo` as the runbook describes before you build.
