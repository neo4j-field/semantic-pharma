# Brief: n-pin-certified

Branch `op/b3-n-pin-certified`. Track: the certified-tiebreak review SHOULD-2 and seq's ruling of 2026-12-07, which puts this pin before R5 and before pre-registration 3. Cut it from `b3` only after `op/b3-certified-tiebreak` merges. The driver says when. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief.

## Goal

Arm N runs the certified SQL text that `pharma-neo build` writes into CertifiedQuery nodes from `semantic/shared/certified/*.sql`. `ARM_N_LAYER` hashes only `semantic/neo4j/*.cypher`, so it cannot see a change to that text. After this branch, the arm N pin covers both sets of files, and a change to either one fails CI.

## Acceptance rules

1. **The wider hash:** In `tests/pharma_eval/test_supply_demo_fence.py`, the arm N digest covers `semantic/neo4j/*.cypher` and `semantic/shared/certified/*.sql`. Files go in sorted order by repo-relative path. Each file feeds the digest as its repo-relative path, a zero byte, its bytes and a zero byte. Use the repo path, not the bare name, so two files with the same name in different folders cannot collide.
   The same test asserts that no hashed file holds a zero byte, so no file's bytes can be read as a separator [seq NIT, 2026-12-07].
2. **The new pin:** `ARM_N_LAYER` is set to the value a fresh run gives on this branch. The comment above it names this brief.
3. **Tests that fail without it:** Show that each of these mutants fails the fence test, then revert it:
   - one byte changed in a certified SQL file;
   - one byte changed in a `.cypher` file;
   - the certified glob dropped from the digest.
4. **No other change:** `ARM_D_LAYER`, the N build and the tools stay as they are.

## Paths

```paths
tests/pharma_eval/test_supply_demo_fence.py
```

## Stop line

Stop and report if the diff passes 60 changed lines.
