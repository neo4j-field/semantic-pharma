# Brief: drift-sections

Branch `op/b3-drift-sections`. Track: Phase 3, backlog 34, a lead ruling of 2026-11-29T17:07Z. olliz can overrule it before the merge.

## Goal

`pharma-score report` refuses scores that hold more than two sections. A section is one batch and replicate pair. The check is in Table 12, the drift table, at `src/pharma_eval/scoring/report.py:444`. The B3 batch will run more than two replicates, because the plan's power estimate needs 3 to 7 times B2's runs. Table 12 must take any number of sections, so the B3 batch gets a report.

## Acceptance rules

1. **Any number of sections:** With 2 or more sections, Table 12 compares each later section with the first one, in `started_at` order. It gives one row per arm and later section, with the same columns and estimate as today. Each comparison gets the line `"<later> minus <first>, strict per question."` before its rows, as today. With two sections, the output is exactly what it is today. The `"at most 2"` error is removed.
2. **Pairs check per section:** Each later section must hold the same arm and question pairs as the first section. If one does not, the existing `"arm/question [...] has no run in both sections"` error is raised.
3. **Learning note:** The `LEARNING` line appears once when any later section meets today's rule: arm D's interval leaves out zero while W's and N's both hold zero.

## Paths

```paths
src/pharma_eval/scoring/report.py
tests/pharma_eval/test_scores_report.py
```

## Docs

- `docs/evaluation.md` line 256 says Table 12 gives the drift "between the two sections". Change it to say "between the first section and each later one".
- The `_drift` docstring says "section 2 minus 1". Make it match.

## Checks

- `timeout 600 uv run pytest tests/pharma_eval/test_scores_report.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- Push `op/b3-drift-sections` with `git push origin op/b3-drift-sections`. Then run `uv run python scripts/b2/ci_wait.py op/b3-drift-sections <full tip SHA> --worktree <your worktree> < /dev/null` in the background.

size estimate: 40 changed lines: about +10 source and +12 test lines in `eval`. The `eval` headroom is about 136 source and 266 test lines, so this fits.

## Rulings already made

- **Tests:** The existing `three-sections` row in the edge-case table, which expects the `THREE` error, becomes the rule 1 test. It expects a table with two comparisons, `B2 r2 minus B2 r1` and `B2 r3 minus B2 r1`. Put the rule 2 and rule 3 cases for three sections in the same table. Do not add a new test function unless a rule cannot go in that table.
- **First section as baseline:** Each later section is compared with the first. Consecutive pairs and an all-sections test are out of scope.
- **No real data:** Tests use the existing `_drift` and `_rows` helpers with made-up rows. No builder gets B2 records, the Haiku copy or any question text.
- **Merging b3:** Do not `git merge b3` unless the lead asks. `git fetch` is denied, so a merge always uses the local ref: `git merge b3`.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name. Write the failing tests first and commit them before the code.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** No Docker tests, because the full suite runs in CI. Keep the load light, and run only the test file named above.
- **B2 and MAIN:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files or answer keys, the B3 sealed area, or `semantic-pharma-b3-scratch/`.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-drift-sections`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
