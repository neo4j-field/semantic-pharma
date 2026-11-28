# Brief: q-check-rerun

**Track:** Q, step B-4 tooling: the question validator, part 4 of 4. **Branch:** `wp/q-check-rerun`. **Written:** 2026-11-28T06:16:33Z by the lead.

## Goal

Add the rerun mode to `scripts/b2/check_questions.py`. Parts 1 to 3 check the shape of an author folder and run no query. After the generator plants the traps, the lead runs `check_questions.py --rerun <folder>` on each author folder in the sealed area. It reruns every author query on the planted data and prints only ids with pass or fail, so the lead can mark each confirmed `needs_trap` key final without reading any key or SQL. The post-move mode waits for the pilot and is not in this branch.

Read these first. They are the spec:

- `docs/b2/design.md` section 7, the "Trap rerun" bullet (line 294) and the "After the post-pilot change" bullet (line 295).
- `docs/plans/codex-questions.md` Part 2, section 5.3 "Traps the data does not hold yet", and section 8, the "Rows to facts" and "Tolerance" bullets. `.claude/agents/question-author.md` carries the same Part 2 text. Read it, never edit it, because it is pinned.
- The current `scripts/b2/check_questions.py`, `scripts/b2/duck.py` and `tests/scripts/test_check_questions.py`.

## Acceptance rules

1. **Command:** `check_questions.py --rerun <folder>` runs the rerun mode on each author half the folder holds, `author/` and `gpt-fallback/`. It does not touch `keycheck/`. Without `--rerun` the command works exactly as today.
2. **Shape first:** The rerun mode first runs today's checks on the folder. If any fails, it prints those failure lines as today, runs no query and exits 1.
3. **One load:** It loads the data once, with `duck.sources(duck.DATA)` and `duck.connect` in a new empty temp folder, and runs every query on that one connection. It does not copy or edit `duck.py`.
4. **Rows to facts:** It turns each query's rows into a fact value by the section 8 "Rows to facts" rules: `value` is the one cell of a one-row, one-column result, `set` is the distinct values of the one column, with `[]` for no rows, `ranked_list` is the one column in row order, and `boolean` is the one cell as `true` or `false`. Any other result shape fails the fact.
5. **Match:** A value matches its key by the fact's tolerance: `{abs: x}` and `{rel: x}` for numbers, and `exact` after trimming and case-folding for text and ISO dates. A set matches as a set, a ranked list in order and a boolean exactly. Put the matching cases in one table-driven test.
6. **Pass or fail:** A question passes when every `sql` or `spec` fact's query, hop queries included, gives a value that matches its `key`, and every misreading's query gives a value that does not match its named fact's `key`. `policy` facts have no query and are skipped. A query that raises fails the question. This holds the same for `key_status: final` and `needs_trap`: a `needs_trap` question passes when its traps planted. A question with `dropped: true` is skipped.
7. **Output:** It prints one line per question, `<id> pass` or `<id> fail`, sorted by id, and nothing else: no values, keys, SQL, error text or question text. It exits 0 when every question passes, else 1. It writes no file in the folder.

## Paths

```paths
scripts/b2/check_questions.py
tests/scripts/test_b2_duck.py
```

`tests/scripts/test_b2_duck.py` is open only to add `"duck"` to `_ALLOWED_IMPORTS` (lead ruling 2026-11-28T06:29:10Z).

Tests go in `tests/scripts/test_check_questions.py`. They build a tiny data folder in `tmp_path` and point `duck.DATA` at it with `monkeypatch`. Make it with `duckdb` `COPY ... TO ... (FORMAT parquet)`. Start from the existing full-half fixture builder, and do not add a second builder. The scripts package has no line budget, but the test ratio applies: at most 1.2 test lines per added source line.

## Docs to update

Only the script's docstring: one short paragraph for the rerun mode, in the same style as parts 1 to 3, with the usage line.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Push `wp/q-check-rerun` and run `uv run python scripts/b2/ci_wait.py wp/q-check-rerun <full sha> < /dev/null` in the background. It must exit 0.

size estimate: 250 changed lines

## Rulings already made

- **One file:** `check_questions.py` stays one file, because `worktree.py` copies only it and `duck.py` into the author view. It imports `duck`, which sits beside it there.
- **Read only:** The rerun mode marks nothing. The lead sets `key_status: final` on each passing `needs_trap` question by hand.
- **Ids only:** The output carries ids and pass or fail only, so the lead's context and the logs never hold keys or SQL. It does not say why a question failed. The author finds that out in the revision run.
- **Author halves only:** The lead's rerun of the key-checker queries after the post-pilot change is a later step, not in this branch.
- **No time budget:** It records no run time. The live key check sets the time budget.
- **Imports:** Only the standard library, `duckdb`, `sqlglot`, `pydantic`, `yaml` and `duck`. The part 1 import test keeps the list.
- **Probe files:** A builder may make probe files in its own worktree, but it deletes them before the fast check.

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
- Add no option, flag, setting, abstraction or process that the plan does not name. `--rerun` is the one flag the plan names.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/scripts/test_check_questions.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test file you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
