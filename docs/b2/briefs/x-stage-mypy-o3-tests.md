# Brief: x-stage-mypy-o3-tests

**Track:** X, the test half of the Stage mypy fix after the stage O3 checkpoint. **Branch:** `wp/x-stage-mypy-o3-tests`. **Written:** 2026-11-28T10:29:03Z by the lead.

## Goal

`docs/b2/briefs/x-stage-mypy-o3.md` gives the 17 full mypy errors. One branch could not fix them all, because the fast check's test ratio refuses 14 test lines against 5 source lines. So the fix is split by path. `wp/x-stage-mypy-o3` keeps only the three `src/` files. This branch makes the test file fixes and changes no source line, so the ratio does not apply.

The fixes are already written on the unpushed local branch `wp/x-stage-mypy-o3`, which your worktree can see because all the worktrees share one repository. Read them with `git diff 896f2f0640969593adebe9770b64ae7cd6ea5250..a9cc56c3271ccb4a7dfe4a8d7347addb95f332c7 -- <path>` for each path below. Apply the same change to each test file with the Edit tool. Do not cherry-pick or check out from that branch.

## Acceptance rules

1. **Same fixes:** Each file below gets the change it has at a9cc56c, and no other change.
2. **No behavior change:** The fixes are type changes only, as rule 2 of `x-stage-mypy-o3.md` says. Do not add a `# type: ignore`.
3. **No new tests:** This branch adds no test. The changed tests are the check.

## Paths

```paths
tests/scripts/test_leak_scan.py
tests/pharma_semantic_neo4j/test_config.py
tests/pharma_eval/test_extract.py
tests/pharma_eval/_harness_fakes.py
tests/pharma_eval/test_bench.py
tests/pharma_eval/test_scoring_cli.py
```

**Line budget:** The eval and semantic test counts must not rise. They are flat at a9cc56c.

## Docs to update

None.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest <each test file you change> < /dev/null`, plus `tests/pharma_eval/test_harness_environment.py`, `test_harness_setup.py`, `test_harness_tools.py` and `test_manifest.py`, which use `_harness_fakes.py`.
- Then run `timeout 900 uv run mypy < /dev/null` and put its last line in your report. Until `wp/x-stage-mypy-o3` merges, it should report only the `src/` errors: `auditor.py:360` and `:363`, `route.py:124` and `test_bench.py:52`. `test_bench.py:52` needs the `cli.py` re-export from that branch. Any other error is a finding.
- Push `wp/x-stage-mypy-o3-tests` and run `uv run python scripts/b2/ci_wait.py wp/x-stage-mypy-o3-tests <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 30 changed lines

## Rulings already made

- **Split:** The lead ruled the split at 10:29:03Z. The ratio rule is pinned in the approval record, so it is not waived.
- **Ownership:** `wp/l-knowledge-parity` owns `tests/pharma_semantic_neo4j/`. It is parked, and its diff does not touch `test_config.py`, so this branch may change that one file.
- **`__replace__`:** Keep `INSTANCE_ONE.__replace__(...)` as written. An import of `dataclasses.replace` would raise the semantic test count.
- **Merge of b2:** Do not merge `b2` unless the lead asks.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope, so it goes to `docs/b2/blocked.md`, not into the plan. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test. This branch adds none, by rule 3.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run mypy < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files the Checks name locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
