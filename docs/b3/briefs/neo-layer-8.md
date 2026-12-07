# Brief: neo-layer-8

Branch `op/b3-neo-layer-8`, cut from local b3 and built by lane C's builder. Every rule and hard limit in `redesign-common.md` and `neo-layer.md` binds this branch. It is test-only.

## Why

The lane B review of `dbx-layer-5` found that no test makes the chain step of the P4 skip walk decide anything. Today every linked FK also has a direct path, and a mutant that dropped the chain step still passed. N's walk in `tests/pharma_semantic_neo4j/test_p2_names.py` has the same gap. D's fix is `dbx-layer-6` rule 9. See "Lane B dbx-layer-5 review" in `docs/b3/steps.md`.

## Acceptance rules

1. **Chain walk test:** A unit test runs N's skip walk on made-up table sets. It covers a two-path chain where one table reaches another only through a third, both ways; an unlinked pair; and a table no path reads.
2. **Mutant:** Show that the test fails when the walk keeps only direct paths, and give the result in the report.
3. **No change to the walk:** The walk may move into a small helper so the test can call it. The names test's results do not change.
4. **Citation:** The commit cites "steps.md Lane B dbx-layer-5 review, SHOULD 1".
5. **No Docker.**

## Paths

```paths
tests/pharma_semantic_neo4j/
```

## Stop line

Stop and report if the diff passes 60 changed lines.
