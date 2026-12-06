# Brief: b3-pool-validator

Branch `op/b3-pool-validator`. Track: B3 plan step 3.2a, so that the question validator accepts a pool folder that holds one skill group of 30. The lead wrote this brief on 2026-12-06 and revised it the same day, because the first version gave each group a fixed id block.

## Goal

B3's pool, `PQ01` to `PQ90`, is written in three author runs, one per skill group, with 30 questions each. The driver draws one random order of the 90 ids and gives each run its 30, so an id never shows its group. The validator, `scripts/b2/check_questions.py`, runs after each run. Today a PQ half is one round of 90 that needs 30 per group, so after the first run it fails: the two groups not yet written each have 0 of 30.

The fix: in a PQ half, the skill group tally counts only the groups that hold any question. Each of those must hold 30. A group with no question is not tallied. The KQ half does not change.

## Acceptance rules

1. **Groups present:** In a PQ half, each skill group that holds any question must hold 30 questions. Dropped questions count, as now.
2. **Groups absent:** A skill group with no question in a PQ half gives no failure line.
3. **Any ids:** A group's questions may have any ids from `PQ01` to `PQ90`, in any order. The id number never decides the group.
4. **KQ unchanged:** The KQ half's rules and output lines do not change. Every existing KQ test passes unchanged.
5. **Set and status:** The PQ `set: eval` rule and the `key_status: final` rule do not change.
6. **Docstring:** The module docstring's B3 mix paragraph says that a PQ half tallies only the groups it holds.
7. **Output shape:** A failure line keeps the form `<half>/: <rule>: needs <want>, has <got>`, with counts and ids only.

## Tests

Put the edge cases in one table-driven test, next to `test_a_kq_second_round_has_ten_per_group_on_its_own`:
- One group of 30 on scattered ids passes, for example every third id. So do two groups of 30.
- All 90 pass, as today.
- A group present with 29 questions fails with one count line, and the absent groups give none.
- A group present with 31 questions fails with one count line.

The test helper `_b3q` sets a PQ question's group from its id number. Pass the group in the edit for these cases, so the test does not depend on that mapping.

Change the expected lines of any existing PQ test only where the new rule changes them, and say which in your report.

## Paths

```paths
scripts/b2/check_questions.py
tests/scripts/test_check_questions.py
```

Touch no other file.

## Checks

- While you build, run only the tests you change, by node id: `timeout 900 uv run pytest tests/scripts/test_check_questions.py::<test name> < /dev/null`. When you are done, run the whole file once: `timeout 900 uv run pytest tests/scripts/test_check_questions.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- **Full mypy before you return:** Run `timeout 900 uv run mypy < /dev/null` after the fast check. It must end with `Success: no issues found`. Put its last line in your report.
- Push `op/b3-pool-validator` with `git push origin op/b3-pool-validator`. Then run `uv run python scripts/b2/ci_wait.py op/b3-pool-validator <full tip SHA> --worktree <your worktree> < /dev/null` in the foreground under `timeout 1500`.
- **CI note:** `origin/b3` does not hold this brief yet, so the CI Checks job fails at the scope fence. That is expected. Report the per-job results from `ci_wait.py`. Your local CLEAN fast check is the fence evidence.

## Report

- The base SHA and the tip SHA.
- The last line of full mypy.
- The fast check's diff line.
- The four counts: fast check exit 3s, denied calls, fix rounds and `git merge b3` commits.

size estimate: 70 changed lines, about 20 source and 50 test.

## Ratio

The 1.2 test ratio applies. If the honest tests need more than 1.2 test lines per source line, but no more than 20 extra test lines, commit and report it. The lead may waive up to 20 test lines. Do not pad the source or pack the tests to pass the ratio.

## Rulings already made

- **Groups:** Do not change `GROUPS` or the `Group` type.
- **No new option:** Add no flag or setting. The freeze at step 3.8 records the pool count and the skill mix, so a missing group shows there.
- **Fold rule:** A small follow-up, such as a type fix or a test trim, folds into this branch.
- **Merging b3:** Do not `git merge b3` unless the lead asks. `git fetch` is denied, so a merge always uses the local `b3` ref.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/b3/b3.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Add no option, flag, setting or process code this brief does not name.

## Hard limits

- **Offline only:** Make no live calls, paid calls, deploys or grants. Do not use Genie, the warehouse, the AI Gateway, the Anthropic API or Codex, and do not reset Aura.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** Run no Docker tests, because the full suite runs in CI. Keep the load light, and run only the test file named above.
- **B2 and MAIN:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions.
- **Sealed and scratch:** Never read B2's sealed folder, question files, answer keys or run records. That includes `docs/b2/questions/` at any ref. Never read the B3 sealed area or `semantic-pharma-b3-scratch/`. All test questions are invented fixture text.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-pool-validator`. Stage by path.
- **Warehouse:** Never touch warehouse `1ad956697a680c71`.
- **Guard:** The guard refuses a bare `eval` path argument and a `git grep` whose text holds the word `eval`, so use full paths.
- **Denied commands:** A denied command is a finding. Report it, and do not retry it another way. A narrower or plainer form of the same command counts as a retry.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/scripts/test_check_questions.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
