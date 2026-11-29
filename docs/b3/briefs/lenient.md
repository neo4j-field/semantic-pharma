# Brief: lenient

Branch `op/b3-lenient`. Track: Phase 3, backlog item 26, re-scoped by toq at 2026-11-29T15:55Z and ruled at 16:01Z. The lead wrote this brief from toq's ruling.

## Goal

Port daz's lenient scorer from MAIN onto `b3` as a straight copy. The B2 report uses this scorer in place of design O-16. MAIN commit `bd2eba7a2e37fdbcd063a7b987a41d336fd88232` is local only and is not pushed. The shared object store makes it visible from your worktree, so `git show bd2eba7a` works there. It touches three files:

- `src/pharma_eval/scoring/lenient.py`: a new file, with +171 lines. It holds `lenient_holds`, `Aliases` and `load_aliases` over `data/fabric/dbo` `DC`, `SUPPLIER` and `PLANT`.
- `src/pharma_eval/scoring/compare.py`: +14 and -8 lines. `score_run` gains `holds=fact_holds`.
- `tests/pharma_eval/test_lenient.py`: a new file, with +183 lines. It has 31 cases, and its acceptance rules are in its docstring.

## Acceptance rules

1. **Straight copy:** `git cherry-pick -x bd2eba7a2e37fdbcd063a7b987a41d336fd88232` lands on `op/b3-lenient`. If `compare.py` conflicts, resolve it so that daz's change is kept as written and `b3`'s own lines are kept. Report each conflict hunk and how you resolved it. Make no other edit to daz's three files.
2. **Its tests pass:** `tests/pharma_eval/test_lenient.py` passes, and so do the existing compare tests. The commit brings its own tests, so this port needs no new test and no failing-test-first commit.

## Paths

```paths
src/pharma_eval/scoring/lenient.py
src/pharma_eval/scoring/compare.py
tests/pharma_eval/test_lenient.py
tests/pharma_eval/test_compare.py
```

`tests/pharma_eval/test_compare.py` is listed only so you can run it. Do not edit it. If a compare test fails after the cherry-pick, stop and report it. Do not change the test or daz's code to make it pass.

## Checks

- `timeout 600 uv run pytest tests/pharma_eval/test_lenient.py < /dev/null`.
- `timeout 600 uv run pytest tests/pharma_eval/test_compare.py < /dev/null`. Run it by file, or by node id if the file is slow.
- `uv run mypy src/pharma_eval/scoring/lenient.py src/pharma_eval/scoring/compare.py tests/pharma_eval/test_lenient.py < /dev/null`. Put its last line in your report.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`. The eval line budget is waived for this port by toq's ruling. The lead raises the budget by the port's lines in `op/b3-eval-budget`, which merges first. Until then, the fast check may fail only on the `eval` line budgets. If it fails only there, commit, do not push, and report it. Do not cut lines. If it fails on anything else, fix only what the cherry-pick caused, without changing daz's logic, and report it.
- Push only when the lead says so. Then run `uv run python scripts/b2/ci_wait.py op/b3-lenient <full tip SHA> --worktree <your worktree> < /dev/null` in the background.

size estimate: 368 changed lines. This is above the usual 400-line guide only in the size of daz's commit. Stop and report if the diff differs from daz's commit by more than conflict resolution.

## Rulings already made

- **Straight copy:** toq ruled this is a straight copy of MAIN's commit. One B3 review still applies.
- **Budget waived:** The `eval` line budget is waived for this port only. The lead does that in `eval-budget`, not in this branch, so this branch never touches `scripts/b2/fast_checks.py`.
- **No dependency:** `pyarrow` and `pyarrow-stubs` are already in `pyproject.toml`, so the port needs no new dependency. If it seems to need one, stop. That is a hard limit.
- **Data:** The tests write their own parquet files under `tmp_path`. Never write under `data/`.
- **Not in this branch:** Items 20 and 21 are cut to what the lenient rules do not cover only after this port merges, in their own branches.
- Do not `git merge b3` unless the lead asks. If the lead asks, its message names the `ci_wait.py` option to use.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits

- **Offline only:** no live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** no Docker tests, because the full suite runs in CI. Keep the load light: run only the test files named above, by file or node id.
- **B2 and MAIN:** never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Read daz's commit only with `git show` and `git cherry-pick` in your own worktree. Never read B2's sealed folder, question files or answer keys, or the B3 sealed area.
- **Data:** never write under `data/`.
- **Git:** never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-lenient`.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** the guard refuses a bare `eval` path argument, so use `eval/config` or a full path. A denied command is a finding: report it and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks. A cherry-pick conflict needs `git cherry-pick --continue` after `git add <file>`. `GIT_EDITOR=true` keeps the message.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
