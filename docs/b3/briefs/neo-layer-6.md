# Brief: neo-layer-6

Branch `op/b3-neo-layer-6`, cut from b3 `e5bba2a8` and built by lane C's builder. Every rule and hard limit in `redesign-common.md` and `neo-layer.md` binds this branch. It is a small test-only follow-up to `op/b3-neo-layer-5`.

## Why

The driver ran the Docker tests on the `neo-layer-5` merge. `test_policy_and_context` fails on b3 before that merge too. Its no-match case still expects `POL-AGT-05` alone. Since 2026-11-28, get_context lists the status-scoped policies on every question, and the unit tests in `tests/pharma_semantic_neo4j/tools/test_context.py` expect `POL-GOV-04` there. CI never runs Docker tests, so the stale line went unseen. See the "Docker tests on the merged tip" line in `docs/b3/steps.md`.

## Acceptance rules

1. **The stale line:** In `test_policy_and_context`, the no-match case expects `["POL-AGT-05", "POL-GOV-04"]`. Change nothing else in that test. Cite "steps.md Docker tests on the merged tip" in the commit message.
2. **The docstring [neo-layer-5 recheck NIT]:** The docstring of `test_join_path_finds_the_paths_that_read_each_p2_name` says that the skip groups have no chain-length bound on purpose. An FK whose tables only a chain longer than P4's limit links is meant to fail the test, not to be skipped.
3. **No Docker:** Do not run the Docker test. The driver runs it before the merge. Run ruff and the non-Docker node ids you touch.

## Paths

```paths
tests/pharma_semantic_neo4j/
```

## Stop line

Stop and report if the diff passes 30 changed lines.
