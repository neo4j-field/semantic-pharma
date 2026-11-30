# Brief: b3-question-check

Branch `op/b3-question-check`. Track: Phase 4, the frozen question pool, in stage O7. The lead wrote this brief at 2026-11-30T16:50Z.

## Goal

The question validator, `scripts/b2/check_questions.py`, is B2-shaped. It takes only ids `CQ01` to `GQ24`, it checks B2's skill and difficulty mix, and it forbids any field it does not name. B3's calibration set and pool need three things it lacks:
- **Ids:** The calibration set is 30 dev questions, `KQ01` to `KQ30`. The pool is 90 questions, `PQ01` to `PQ90`.
- **Skill group:** Each question records its skill group, as pre-registration 1.9 requires under "The pool freeze". The report code in `src/pharma_eval/scoring/report.py` reads the field `skill_group` with the values `raw-schema`, `Graph` and `Databricks`. Use those same names and values.
- **B3 mix:** The B3 mix is equal counts per skill group. B2's per-column mixes do not apply.

This branch adds those three things. B2's `CQ` and `GQ` checks stay exactly as they are.

## Acceptance rules

1. **Ids:** `KQ01` to `KQ30` and `PQ01` to `PQ90` are valid ids, as are `CQ01` to `GQ24` today. `KQ31`, `PQ91`, `PQ00` and `CQ25` fail. Put these cases in one table-driven test.
2. **Skill group:** `Question` gains `skill_group`, one of `raw-schema`, `Graph` or `Databricks`. A `KQ` or `PQ` question without it fails. A `CQ` or `GQ` question with it fails.
3. **B3 mix:** An author half with the `KQ` prefix holds 10 questions in each skill group, and every one has `set: dev`. A half with the `PQ` prefix holds 30 in each group, and every one has `set: eval`. Dropped questions count, as they do for B2. Every `KQ` and `PQ` question has `key_status: final`, because B3 plants no traps. These are its mix rules:
   - **Kept:** The per-question kind rules still apply. A C skill is cross-source, with both platforms and 1 to 4 hops. An S skill is single-source, with one platform and 0 hops. An S7 question is Databricks only and lists no tables of record.
   - **Not applied:** B2's scored skill counts, dev kind counts, dev skills, single-source platform split, difficulty mix, policy kinds, W floor and hop spread floors.
   - **The test:** Put the cases in one table-driven test. Each case breaks one rule and gives one failure line.
4. **Key files:** When the author half has a `KQ` or `PQ` prefix, the `keycheck/` key files take that same prefix. A folder with only `keycheck/` takes any valid prefix, as today. One test.
5. **B2 unchanged:** Every existing test in `tests/scripts/test_check_questions.py` passes unchanged.
6. **Docstring:** The module docstring states the new ids, the field and the B3 mix. It is the doc the authors read.

Trap notes need no change. A B3 author writes `trap-notes.yaml` as an empty mapping, `{}`, and gives each question `trap_notes: []`. Confirm in your report that an empty mapping passes.

## Paths

```paths
scripts/b2/check_questions.py
tests/scripts/test_check_questions.py
```

Touch no other file. The validator must stay standalone. It imports only the standard library, duckdb, pydantic, sqlglot, yaml and `duck.py`, never `src/`, so the authors' small venv runs it. So copy the three group names into the validator. Do not import them from `report.py`.

## Checks

- `timeout 900 uv run pytest tests/scripts/test_check_questions.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- **Full mypy before you return:** Run `timeout 900 uv run mypy < /dev/null` after the fast check. It must end with `Success: no issues found`. Put its last line in your report. A reviewer refuses a branch that is not mypy-clean. This is the user's rule of about 16:45Z on 2026-11-30.
- Push `op/b3-question-check` with `git push origin op/b3-question-check`. Then run `uv run python scripts/b2/ci_wait.py op/b3-question-check <full tip SHA> --worktree <your worktree> < /dev/null` in the background.

## Report

- The base SHA and the tip SHA.
- The last line of full mypy.
- The fast check's diff line.
- Whether an empty `trap-notes.yaml` mapping passes.
- The four counts: fast check exit 3s, denied calls, fix rounds and `git merge b3` commits.

size estimate: 120 changed lines, about 50 source and 70 test.

## Ratio

The 1.2 test ratio applies. If the honest tests need more than 1.2 test lines per source line, but no more than 20 extra test lines, commit and report it. The lead may waive up to 20 test lines. Do not pad the source or pack the tests to pass the ratio.

## Rulings already made

- **Group names:** The names are `raw-schema`, `Graph` and `Databricks`, the same as `report.py`. The question text check still forbids the words graph and Databricks in question text. The field is not question text.
- **Two prefixes:** `KQ` is the calibration set and `PQ` is the pool. A second calibration round, if it comes, gets its own brief.
- **No new option:** Add no flag or setting. The id prefix selects the rules, as it selects the column today.
- **Fold rule:** A small follow-up, such as a type fix, a test trim or a ratio fix, folds into this branch.
- **Merging b3:** Do not `git merge b3` unless the lead asks. If it does, its message names the `ci_wait.py` option to use. `git fetch` is denied, so a merge always uses the local `b3` ref.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits

- **Offline only:** Make no live calls, paid calls, deploys or grants. Do not use Genie, the warehouse, the AI Gateway, the Anthropic API or Codex, and do not reset Aura.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** Run no Docker tests, because the full suite runs in CI. Keep the load light, and run only the test file named above.
- **B2 and MAIN:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions.
- **Sealed and scratch:** Never read B2's sealed folder, question files, answer keys or run records. Never read the B3 sealed area or `semantic-pharma-b3-scratch/`.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-question-check`. Stage by path.
- **Warehouse:** Never touch warehouse `1ad956697a680c71`.
- **Guard:** The guard refuses a bare `eval` path argument and a `git grep` whose text holds the word `eval`, so use full paths.
- **Denied commands:** A denied command is a finding. Report it, and do not retry it another way. A narrower or plainer form of the same command counts as a retry.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
