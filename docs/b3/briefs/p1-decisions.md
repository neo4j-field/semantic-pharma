# Brief: p1-decisions

Branch `op/b3-p1-decisions`, built by lane C's builder from b3 `9bba8be5` once `op/b3-neo-layer-4` is pushed. Every rule and hard limit in `redesign-common.md` and `neo-layer.md` binds this branch.

## Why

The P1 equality rule compares the sets of knowledge keys, and `prior_decisions:<id>` keys are in that set. N picks prior decisions with its own `rank_decisions` in `neo4j/tool_context.py`, and D has no copy of that rule. The lane C round 3 review raised this as SHOULD 1. One shared rule keeps D and N equal, the same way lane A's shared matcher does for concepts.

## Acceptance rules

1. **One shared rule:** A function in `src/pharma_semantic/shared/` takes the question text, the known id prefixes, the artifacts already in the context and the prior decisions, and returns the related decisions, best first, at most the decision limit. It uses N's current rule unchanged: two shared terms, or one shared term and one shared artifact, ranked by shared terms plus shared artifacts, then by id.
2. **Typed values:** The inputs and outputs are frozen dataclasses. No `dict[str, Any]` crosses the module boundary.
3. **N calls it:** N's P1 calls the shared function in place of `rank_decisions`, and N's P1 output is unchanged. The existing `tools/test_context.py` tests pass with no change to their expected values.
4. **Behavior tests:** Tests in `tests/pharma_semantic_shared/` pin the rule: a two-term match, a one-term match with a shared artifact, a one-term match without one, the order, the limit, and an id such as `s-104` matched as a whole id only when its prefix is known.
5. **No D change:** Lane B calls the function in its own branch.

## Paths

```paths
src/pharma_semantic/shared/
tests/pharma_semantic_shared/
src/pharma_semantic/neo4j/
tests/pharma_semantic_neo4j/tools/
```

## Stop line

Stop and report if the diff passes 250 changed lines.
