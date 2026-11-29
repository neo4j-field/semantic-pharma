# Brief: validator

Branch `op/b3-validator`. Track: Phase 3, seed list item "Validator", backlog item 6 in `docs/b3/backlog.md`.

## Goal

A fact's `unit` field (`percent` or `fraction`) says the key is a rate. A rate is a computed number, so it needs a numeric tolerance. Today `scripts/b2/check_questions.py` accepts a fact with a `unit` and `tolerance: exact`. Such a fact can pass the key check while it fails to match an answer that differs only in rounding.

## Acceptance rules

1. **A unit needs an abs or rel tolerance:** `fact_fails` reports `"unit: needs an abs or rel tolerance"` for a fact with `unit` set and `tolerance: exact`. The line comes out with the same prefix as the other fact lines, for example `answer_schema.0.unit: needs an abs or rel tolerance`.
2. **Nothing else changes:** a fact with `unit` and an `abs` or `rel` tolerance passes as before, and so does a fact with no `unit`.

Both rules go in one table test, as new rows in the existing `test_tolerance_key_shape_ranked_order_and_portable_sql` table in `tests/scripts/test_check_questions.py`:
- `unit` with `exact` fails with the new line;
- `unit` with `rel` passes.

The existing `_fact(unit="fraction")` row in `test_question_file_must_load_into_its_model` covers `unit` with `abs`.

## Paths

```paths
scripts/b2/check_questions.py
```

Tests go in `tests/scripts/test_check_questions.py`. Docs: none, because no doc describes the `unit` field's rules. Do not touch the sealed area, `eval/questions/` or any question file.

## Checks

- Run only the test file you touch, by file: `timeout 300 uv run pytest tests/scripts/test_check_questions.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN.
- Push `op/b3-validator`, then run `uv run python scripts/b2/ci_wait.py op/b3-validator <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

size estimate: 20 changed lines.

## Rulings already made

- "No tolerance" means `tolerance: exact`, since `tolerance` is a required field.
- A `unit` on a fact whose type is not `value` can then never pass: with `exact` it fails the new rule, and with `abs` or `rel` it fails the existing "tolerance: takes exact" rule. That is intended, so add no separate type rule.
- The check goes in `fact_fails`, next to the other tolerance rules, not in the pydantic model, so that it gives one plain line like its neighbours.
- No new import. `check_questions.py` runs in the author venv, which holds only `duckdb`, `sqlglot`, `pydantic` and `pyyaml`.
- **Line budget:** if the fast check's ratchet fails for this script's package, pay for the new lines with behavior-preserving cuts in the files you touch and list each cut in your report. Do not pack lines to save lines. If you cannot reach CLEAN without changing behavior, stop and report.
- **Size stop line:** stop and report only if the diff passes 400 changed lines.
- Do not `git merge b3` unless the lead asks. If the lead asks, its message names the `ci_wait.py` option to use.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits while B2 runs

- **Offline only:** no live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** no Docker tests, because the full suite runs in CI. Keep the load light: run only your own tests, by file or node id.
- **B2:** never write to, commit in, or run git or tmux against the B2 tree, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files or answer keys, or the B3 sealed area.
- **Data:** never write under `data/`.
- **Git:** never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-validator`.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** the guard refuses a bare `eval` path argument, so use `eval/config` or a full path. A denied command is a finding: report it and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
