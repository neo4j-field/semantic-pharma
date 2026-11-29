# Brief: q-unit-field

**Track:** Q, the second reseal, for the unit field. **Branch:** `wp/q-unit-field`. **Written:** 2026-11-29T03:34:38Z by the lead.

## Goal

The scorer's `Fact` model in `src/pharma_eval/scoring/answer_schema.py` takes an optional `unit`, `percent` or `fraction`, since `s-score-normalize`. The question validator `scripts/b2/check_questions.py` has its own `Fact` model with `extra="forbid"` and no `unit`. So it rejects a question file that gives a fact a unit. The validator must accept the same field with the same values, so question files can carry a unit.

Write the failing test first, then the code.

## Acceptance rules

1. **Unit field:** `Fact` in `scripts/b2/check_questions.py` takes `unit: Literal["percent", "fraction"] | None = None`, the same as the scorer's model. Any other value fails with the pydantic message under `answer_schema.<i>.unit`. Nothing else in the validator changes.
2. **Tests:** Add two rows to the existing table of `test_question_file_must_load_into_its_model` in `tests/scripts/test_check_questions.py`: `_fact(unit="fraction")` with no failure, and a unit outside the two values with its `answer_schema.0.unit: Input should be 'percent' or 'fraction'` line. Add no new test.
3. **Docs:** If the `check_questions.py` module docstring lists the fact fields, add `unit` there. Otherwise change no docs.
4. **Scope:** `check_questions.py` must stay standalone, importing only the standard library, duckdb, pydantic, sqlglot, yaml and `duck`. Do not import `pharma_eval`.

## Paths

```paths
scripts/b2/check_questions.py
tests/scripts/test_check_questions.py
```

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null` until it ends with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 600 uv run pytest tests/scripts/test_check_questions.py < /dev/null`.
- Push `wp/q-unit-field` and run `uv run python scripts/b2/ci_wait.py wp/q-unit-field <full 40-hex sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 5 changed lines. Stop and report at 400.

## Rulings already made

- **Scope:** daz's ruling at 03:32Z, with the user's go, asks for a second offline reseal that adds units to 10 sealed facts. The validator must pass on them before the reseal. This branch is the least change that lets it pass. The lead ruled it at 2026-11-29T03:34:38Z.
- **Never:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. Never read the sealed area, `runs-local/`, `eval/results/` or the author view. Builders cannot remove untracked files, so make no probe files. Do not merge b2 until the lead asks. Builders never rebase. Do not use `git revert`. To restore a file, read it with `git show <ref>:<path>` and write it back with the Write tool.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope. The lead decides it and logs the call on the board. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 600 uv run pytest tests/scripts/test_check_questions.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
