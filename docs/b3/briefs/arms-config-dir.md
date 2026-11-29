# Brief: arms-config-dir

Branch `op/b3-arms-config-dir`. Track: Phase 3, backlog item 10 in `docs/b3/backlog.md`: "`arms.yaml` dry run reads `--config-dir`, not a fixed repo path".

## Goal

`pharma-eval dry-run --config-dir <dir>` builds each arm's tool registry from `<dir>/arms.yaml` (`cmd_dry_run`, `src/pharma_eval/agent/cli.py:249`). The system prompt's tool paragraph does not. `_tool_paragraph` in `src/pharma_eval/agent/prompts.py` always reads `ARMS_CONFIG`, the repository's `eval/config/arms.yaml`. So a dry run on another config dir sends the model a prompt that lists the repository's tools, not the ones its registry holds. The prompt should list the tools from the same `arms.yaml` the run uses.

## Acceptance rules

1. **Dry run uses its config dir:** a dry run with `--config-dir` set to a temp copy of `eval/config` puts the tools from that copy's `arms.yaml` into each arm's system prompt. In the test, the copy's `arms.yaml` leaves one tool out of one arm, and that arm's recorded system prompt has no line for the tool.
2. **Default unchanged:** a run that passes no arms path still reads `ARMS_CONFIG`. The existing prompt tests pass unchanged, including `test_loop_runner.py`, both `test_arm_neutral_text.py` files and `test_dry_run_cli`.

Rule 1 is one new test, or new rows on `test_dry_run_cli` in `tests/pharma_eval/test_loop_runner.py`. Read the system prompt from what the dry run writes: the transcript or the raw file, whichever already holds it. Do not add a field to a record for this. Rule 2 is covered by the existing tests.

## Paths

```paths
src/pharma_eval/agent/prompts.py
src/pharma_eval/agent/runner.py
src/pharma_eval/agent/cli.py
```

Tests go in `tests/pharma_eval/`. Docs: none beyond a docstring that names the fixed path. The `prompts.py` module docstring says the tools come "from eval/config/arms.yaml", so make it say "from the run's arms.yaml".

## Checks

- Run only the test files you touch, by file. For example: `timeout 600 uv run pytest tests/pharma_eval/test_loop_runner.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN.
- Then run `uv run mypy` on each test file you touch, for example `uv run mypy tests/pharma_eval/test_loop_runner.py < /dev/null`. Put its last line in the report. The fast check's mypy does not cover `tests/`.
- Push `op/b3-arms-config-dir`, then run `uv run python scripts/b2/ci_wait.py op/b3-arms-config-dir <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

size estimate: 50 changed lines.

## Rulings already made

- **The path:** `system_prompt` takes the `arms.yaml` path as a keyword argument whose default is `ARMS_CONFIG`, and passes it to `_tool_paragraph`. `Runner` gets one field for the same path, with the same default, after its required fields, and passes it to `system_prompt`. `cmd_dry_run` sets it to `args.config_dir / "arms.yaml"`. `open_runner` and every other caller keep the default. Name the argument and the field the same.
- No new CLI option. `--config-dir` already exists.
- **Line budget:** package `eval` is over its pinned budget, so this branch must be net zero or less there. Pay for the new lines with behavior-preserving cuts in the files you touch, and list each cut in your report, with its file and what it was. Do not pack lines (no joined statements, no lost names) to save lines. If you cannot reach CLEAN without changing behavior, stop and report.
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
- **Git:** never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-arms-config-dir`.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** the guard refuses a bare `eval` path argument, so use `eval/config` or a full path. A denied command is a finding: report it and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
