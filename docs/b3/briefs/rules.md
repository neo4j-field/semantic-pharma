# Brief: rules

Branch `op/b3-rules`. Track: Phase 2, item "Allow rules per stage".

## Goal

Each stage lists the allow rules it needs, in the batch config. A `rules` script compares a stage's list with the permission allow lists in the settings files and prints each missing rule, so the operator can send the user the missing rules before the stage starts. Agents never edit permission rules, and this script never writes a settings file.

## Acceptance rules

1. **Stages in the config:** `scripts/b2/batch_config.py` gains one field, `stages`, a mapping from a stage name to its list of allow rule strings. A stage name matches the launcher's stage name form, `[OL][1-9][0-9]?`, such as `O2`. A bad name or a rule that is not a non-empty string raises the module's existing error, naming the field. Extend the existing table-driven bad-config test with these rows.
2. **The B3 stages:** `eval/config/batches/b3.yaml` lists stage `O2` with the two allow rules the lead uses this stage, copied exactly from `.claude/settings.json`: `Bash(gh workflow run b3.yml --ref b3)` and `Bash(uv run python scripts/b2/*)`. The existing B3 file test also checks that `load` reads it with that stage.
3. **The rules command:** `uv run python scripts/b2/rules.py <stage> < /dev/null` loads `eval/config/batches/b3.yaml` under its `ROOT`, reads `permissions.allow` from `.claude/settings.json` and `.claude/settings.local.json` under the config's `tree` (a missing local file counts as an empty list; a file that does not parse is an error), and prints one line per stage rule that neither file holds, as `missing: <rule>`. It compares rule strings exactly. It exits 0 with the line `rules ok: <stage>, <n> rules present` when none is missing, 1 when any is missing, and 2 with a usage line for an unknown stage or a bad argument count. One table-driven test runs `main` against settings files in `tmp_path`: all present, one missing in the project file but present in the local file, two missing, no local file, an unknown stage.

The script reads the settings files only. It never writes, edits or creates one.

## Paths

```paths
scripts/b2/rules.py
scripts/b2/batch_config.py
eval/config/batches/b3.yaml
```

Tests go in `tests/scripts/test_b2_rules.py` and the existing `tests/scripts/test_b2_batch_config.py`. A module docstring in `rules.py` gives the usage. No other doc changes.

## Checks

- `timeout 300 uv run pytest tests/scripts/test_b2_rules.py tests/scripts/test_b2_batch_config.py < /dev/null`, by file only.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN.
- `uv run python scripts/b2/ci_wait.py op/b3-rules <full tip SHA> < /dev/null` in the background, green.

size estimate: 160 changed lines

## Rulings already made

- The stage lists live in the batch config, not in a new file.
- Exact string compare. No glob matching between rules, no rule parsing.
- The settings files are JSON, read with the standard `json` module. Pydantic validates only the shape this script needs (`permissions.allow` as a list of strings).
- No option or flag beyond the one stage argument.
- No new dependency.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`. Never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules, with one test per acceptance rule and the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits while B2 runs

- Offline only: no live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- Never edit `.claude/settings.json`, `.claude/settings.local.json` or any permission rule.
- No Docker tests. The full suite runs in CI.
- Light load: run only your own tests, by file or node id.
- B2 data is read-only, and this branch needs none of it. Never write, commit, run git or tmux against the B2 tree, `b2`, `b2-start` or the B2 sessions.
- Never write under `.git/info` or change shared git config. Never start a git gc.
- Never force-push. Push only `op/b3-rules`.
- Warehouse `1ad956697a680c71` is never touched.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
