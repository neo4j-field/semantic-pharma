# Brief: q-check-floor

**Track:** Q, scope ruling R1 (B-4 tooling, validator part 5). **Branch:** `wp/q-check-floor`. **Written:** 2026-11-28T08:06:37Z by the lead.

## Goal

The question validator counts the arm W floor. Every eval and dev question in skills C1, C2, C4, C5, S1, S2 and S4 must have `w_answerable: true`. A question in those skills with `w_answerable: false` fails its author half, with a line that names its id.

Read these first. They are the spec:

- `docs/b2/inputs/scope-1128/scope-1128.md`, section R1.
- `docs/plans/codex-questions.md` Part 2, section 5.1, the "W floor" bullet. `.claude/agents/question-author.md` carries the same Part 2 text. Read it, never edit it, because it is pinned.
- The current `scripts/b2/check_questions.py`, from `mix_fails` (line 602) and the `named` helper (line 575), and `tests/scripts/test_check_questions.py`.

## Acceptance rules

1. **Floor:** In each author half, every question whose skill is C1, C2, C4, C5, S1, S2 or S4, eval or dev, with `w_answerable: false` breaks the floor. The validator prints one line in today's mix line form, `<half>/: w floor: needs w_answerable true, has <ids>`, with the ids sorted, and exits 1. Questions in other skills may be `true` or `false`. A dropped question is still counted, as the other mix rules count it.
2. **Where it runs:** The floor runs with the other mix rules, on `author/` and `gpt-fallback/` only. It does not run on `keycheck/`, which has no skill.
3. **One test:** Extend the existing mix test table with these rows: an eval C1 question with `false` fails, a dev C4 question with `false` fails, an S3 question with `false` passes, and every floor question with `true` passes.

## Paths

```paths
scripts/b2/check_questions.py
```

Tests go in `tests/scripts/test_check_questions.py`. Start from the existing full-half fixture builder, and do not add a second builder. The scripts package has no line budget, but the test ratio applies: at most 1.2 test lines per added source line.

## Docs to update

Only the script's docstring: one sentence in the "Mixes" paragraph.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 600 uv run pytest tests/scripts/test_check_questions.py < /dev/null`.
- Push `wp/q-check-floor` and run `uv run python scripts/b2/ci_wait.py wp/q-check-floor <full sha> < /dev/null` in the background. It must exit 0.

size estimate: 40 changed lines

## Rulings already made

- **Settled tags:** The validator reads the tag in each author file. The lead writes the settled tag there after the key comparison, so the same check counts the settled tags.
- **Stop:** A shortfall on the settled tags is one `blocked.md` stop. That is the lead's step, not code.
- **One file:** `check_questions.py` stays one file and keeps its imports: only the standard library, `duckdb`, `sqlglot`, `pydantic`, `yaml` and `duck`.
- **Author view:** Both authors run the validator from a copy in the author view. The lead rebuilds that copy after this branch merges, at a point where no author run is going.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope, so it goes to `docs/b2/blocked.md`, not into the plan. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 600 uv run pytest tests/scripts/test_check_questions.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test file you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
