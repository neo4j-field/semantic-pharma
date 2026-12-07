# Brief: neo-layer-7

Branch `op/b3-neo-layer-7`, cut from local b3 and built by lane C's builder. Every rule and hard limit in `redesign-common.md` and `neo-layer.md` binds this branch.

## Why

D's P1 must give N's P1 shape, item for item. N's row-shaping helpers in `src/pharma_semantic/neo4j/tool_context.py` turn store rows into P1 entries, and they depend only on plain rows. Moving them into `shared/` lets D's `dbx-layer-7` call the same code on its own store's rows. P2 already works this way through `tags_and_constraints`. See the "D's P1 stop" line in `docs/b3/steps.md`.

## Acceptance rules

1. **Move, don't change:** Move the pure row-shaping helpers to a new module, `src/pharma_semantic/shared/context_shape.py`. These are `keyed`, `guided`, `concept_entry`, `platform_entry`, `context_table`, `knowledge_keys`, `context_policies`, `prior_decisions` and `described`, plus the private helpers they need. N imports them from there. The helpers take rows as `dict[str, Any]`, so `shared/` imports nothing from `neo4j/`.
2. **The matcher stays:** `rank_concepts` and the word helpers stay in `neo4j/` unless a moved helper needs them. Name any you move.
3. **No behavior change:** N's P1 output does not change. The existing N tests pass unchanged. Add one test in `tests/pharma_semantic_shared/` that pins one entry of each kind on a small row, so the shared module has its own tests.
4. **Citation:** Commit messages cite "steps.md D's P1 stop".
5. **Rows only [seq S1]:** `shared/context_shape.py` works only on the rows passed in. It reads no file and imports no knowledge loader, so D cannot reach the YAML through it. A test checks its imports.
6. **No Docker:** The driver runs the Docker tests before the merge.

## Paths

```paths
src/pharma_semantic/neo4j/
src/pharma_semantic/shared/context_shape.py
tests/pharma_semantic_neo4j/
tests/pharma_semantic_shared/
```

## Stop line

Stop and report if the diff passes 250 changed lines, not counting moved lines, or if a helper turns out to need the graph.
