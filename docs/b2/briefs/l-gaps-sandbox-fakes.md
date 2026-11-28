# Brief: l-gaps-sandbox-fakes

**Track:** L, B-8 part 4, the first of three branches for the arm N sandbox gap. **Branch:** `wp/l-gaps-sandbox-fakes`. **Written:** 2026-11-28T17:33:23Z by the lead.

## Goal

`docs/b2/briefs/l-gaps-sandbox.md` closes the last one-sided gap. Its branch could not pass the pinned test ratio: 36 test lines for 7 source lines, cap 1.2. So the work is split by path into three branches, the way `x-stage-mypy-o3` was split. This branch is the first. It makes the test fakes return the `status_tables` field that the changed `policy_rules` read will return. It changes no source line, so the ratio does not apply. The current code ignores the extra field, so every test stays green.

The changes are already written on the unpushed local branch `wp/l-gaps-sandbox`, which your worktree can see because all the worktrees share one repository. Read them with `git diff 7a63127bf3beda9294a5778723658ed2823995a2..07fe8d5646764aa1d95c780727e8e5956c22e162 -- <path>` for each path below. Apply only the hunks named here, with the Edit tool. Do not cherry-pick or check out from that branch.

## Acceptance rules

1. **Same fakes:** `tests/pharma_semantic_databricks/conftest.py` gets the `status_tables` entry of the `PlanGraph` policy rows, as at 07fe8d5. `tests/pharma_semantic_neo4j/tools/conftest.py` gets the `OLD_SALES` constant and the `status_tables` entry on each of the 5 `POLICIES` rows, as at 07fe8d5. Make no other change. Leave `CONTEXT_POLICY_KEYS` alone, because the source change comes in the next branch.
2. **No behavior change:** No source file changes, and no test changes what it asserts.
3. **No new tests:** This branch adds no test. The existing tests that use these fakes are the check.

## Paths

```paths
tests/pharma_semantic_databricks/conftest.py
tests/pharma_semantic_neo4j/tools/conftest.py
```

**Line budget:** About 11 added test lines and no source lines. The semantic test count rises by those lines, which the operator's ruling stamped 15:55Z allows until B2.b ends.

## Docs to update

None.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/pharma_semantic_databricks tests/pharma_semantic_neo4j < /dev/null`.
- Push `wp/l-gaps-sandbox-fakes` and run `uv run python scripts/b2/ci_wait.py wp/l-gaps-sandbox-fakes <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 11 changed lines

## Rulings already made

- **Split:** The lead ruled the split at 17:33:23Z. The ratio rule is pinned in the approval record, so it is not waived. The three branches merge in order: this one, then `wp/l-gaps-sandbox` with the source change, then `wp/l-gaps-sandbox-test` with the rule 2 table test.
- **Ownership:** `wp/l-gaps-sandbox` owns these two paths. It is parked unpushed until this branch merges, and it then merges `b2`, so the same lines arrive with no conflict.
- **Merge of b2:** Do not merge `b2` unless the lead asks.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope. The lead decides it and logs the call on the board. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test. This branch adds none, by rule 3.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_semantic_neo4j < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test folders the Checks name locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
