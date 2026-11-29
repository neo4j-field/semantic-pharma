# Brief: batch-config

Branch `op/b3-batch-config`. Track: Phase 2, items "Batch config" and "Results outside the tree".

## Goal

One YAML file per benchmark batch says where the batch lives and what it turns on. It is read at one boundary into a frozen, typed Pydantic model, and a bad value raises an error that names the field. This branch adds the model, its loader and the B3 batch file. It also makes the in-tree results folder git-ignored, so a finished phase leaves the tree clean.

`scripts/b2/launch.py` and `scripts/b2/watcher.py` are pinned files. This branch does not touch them. Their wiring waits on a blocked entry. Later branches add `ready` and `rules`, which load this config.

## Acceptance rules

1. **The model:** `scripts/b2/batch_config.py` defines a frozen Pydantic model with `extra="forbid"`, and a `load(path: Path) -> BatchConfig` function. The fields are:
   - `name`: the batch name, such as `b3`;
   - `branch`: the lead branch;
   - `tree`, `worktrees`, `scratch`, `sealed`: absolute folder paths, with `~` expanded;
   - `lead_tmux`, `watcher_tmux`: the two tmux session names;
   - `state`: the state folder, relative to `tree`;
   - `records`: the records folder, relative to `tree`, which holds the board, audit log and blocked file;
   - `persona`, `approval`, `plan`: file paths relative to `tree`;
   - `modules`: the benchmark modules the batch turns on, as Python module names;
   - `results`: the results folder, an absolute path. When the file leaves it out, it defaults to `<scratch>/results`.
2. **A bad config refuses:** `load` raises one error type, defined in the module, for each of these. Its message names the bad field:
   - a missing file, or YAML that does not parse;
   - a missing field or an unknown field;
   - a relative path where an absolute one is needed;
   - a `persona`, `approval` or `plan` file that does not exist under `tree`;
   - `lead_tmux` equal to `watcher_tmux`;
   - a module name that `importlib.util.find_spec` cannot find;
   - a `results` folder inside `tree`.
   All of these go in one table-driven test.
3. **The B3 file:** `eval/config/batches/b3.yaml` describes B3, and `load` reads it with no error. A test checks that its values match the constants in `scripts/b2/launch.py` and `scripts/b2/watcher.py`: the branch, both tmux names, and the state folder, persona and approval record relative to the script's `ROOT`. Those scripts derive their folders from `ROOT`, and a builder worktree's `ROOT` is not the lead tree, so the folders are not compared with the constants. Instead the test checks that `tree.name` is `semantic-pharma-b3` and that `worktrees`, `scratch` and `sealed` are its siblings named `<tree name>-wp`, `-scratch` and `-sealed`, the pattern both scripts use. The file writes its absolute paths with `~`, such as `~/projects/neo4j-field/semantic-pharma-b3`, so they hold on the laptop and in CI. That test reads the constants and never changes the two files. `modules` lists `pharma_eval.bench` and `pharma_eval.scoring`. `plan` is `docs/plans/b3-plan.md`. `results` is left out, so it takes the default outside the tree.
4. **Results outside the tree:** `.gitignore` ignores the in-tree results folder `/eval/results/` for new files. Files already tracked there stay tracked. One test makes a throwaway git repo in `tmp_path` with this tree's `.gitignore` committed, writes a fake finished phase under `eval/results/<phase>/` (a `runs.jsonl` and one transcript file), and finds `git status --porcelain` empty.

## Paths

```paths
scripts/b2/batch_config.py
eval/config/batches/b3.yaml
.gitignore
```

Tests go in `tests/scripts/test_b2_batch_config.py`. Update the comment above the `.gitignore` results lines so it stays true. No other doc changes.

## Checks

- `timeout 300 uv run pytest tests/scripts/test_b2_batch_config.py < /dev/null`, by file only.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. It runs strict mypy on `scripts/b2`.
- `uv run python scripts/b2/ci_wait.py op/b3-batch-config <full tip SHA> < /dev/null` in the background, green.

size estimate: 250 changed lines

## Rulings already made

- The model lives in `scripts/b2/`, not `src/pharma_settings/`. The settings package is already over its 300-line source budget.
- `launch.py` and `watcher.py` are not edited. That wiring waits on BLK-1 in `docs/b3/blocked.md`.
- The default results folder is `<scratch>/results`, outside the tree.
- YAML, read with `yaml.safe_load`, as `eval/config/arms.yaml` is. Pydantic and PyYAML are existing dependencies. Add none.
- No CLI entry point in this branch. `ready` and `rules` are the scripts that load the config.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`. Never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules, with one test per acceptance rule and the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits while B2 runs

- Offline only: no live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- No Docker tests. The full suite runs in CI.
- Light load: run only your own tests, by file or node id.
- B2 data is read-only, and this branch needs none of it. Never write, commit, run git or tmux against the B2 tree, `b2`, `b2-start` or the B2 sessions.
- Never write under `.git/info` or change shared git config. Never start a git gc.
- Never force-push. Push only `op/b3-batch-config`.
- Warehouse `1ad956697a680c71` is never touched.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
