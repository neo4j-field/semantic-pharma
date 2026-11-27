# Brief: x-sqlglot-guard-harness

**Track:** X Cleanup, proposal section 6 "One-off scripts". **Branch:** `wp/x-sqlglot-guard-harness`. **Written:** 2026-11-27T22:03:08Z by the lead.

## Goal

Delete the one-off sqlglot guard evaluation harness and its test. The evaluation ran once and its result is recorded in `langgraph.md`. `sql_guard.py` stays as it is.

## Acceptance rules

1. `scripts/eval_sqlglot_guard.py` and `tests/scripts/test_eval_sqlglot_guard.py` are gone.
2. The "Result: no switch" note in `langgraph.md` no longer says the harness stays. Replace only its last sentence with one that says the harness was deleted in B2 cleanup and that the note above records its result. Change nothing else in that file.
3. No file in the repo still names `eval_sqlglot_guard` outside `docs/` and `langgraph.md`'s history. Check with `grep -rn eval_sqlglot_guard --exclude-dir=.git --exclude-dir=.venv .` and leave every hit under `docs/` alone.
4. `src/` is unchanged.

## Paths

```paths
scripts/eval_sqlglot_guard.py
tests/scripts/test_eval_sqlglot_guard.py
langgraph.md
```

## Docs to update

Only the one sentence in `langgraph.md`. Load the `no-emdash` skill before you write it.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Push `wp/x-sqlglot-guard-harness` and run `uv run python scripts/b2/ci_wait.py wp/x-sqlglot-guard-harness <full sha> < /dev/null` in the background. It must exit 0.

## Expected size

About 550 deleted lines and 1 changed line. A pure deletion, so no new tests.

## Rulings already made

- The proposal's section 6 lists this script for deletion with its tests.
- The guard stays. This branch does not touch `sql_guard.py` or its tests.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope, so it goes to `docs/b2/blocked.md`, not into the plan. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least change that meets the acceptance rules above.
- Each acceptance rule gets one test where new code is involved. A pure deletion adds none.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
