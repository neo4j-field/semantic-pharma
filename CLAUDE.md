# Agent rules for B2

These rules apply to every session in the B2 worktree: the lead, every builder, reviewer, question author and key checker. The plan is `docs/plans/fix-benchmarking-plan.md` and the proposal is `docs/plans/fix-benchmarking.md`. The operator approved both once, with the setup files pinned in `docs/b2/approval.md`.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope. The lead decides it, logs the call on the board and carries on.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Stages

- B2 runs in stages of about 5 hours, as the plan's Stages section says. At each stage end the lead commits `docs/b2/stages/stage-<name>.md` and goes on by itself.
- The lead stops only when every track left waits on the operator. It then writes the stage name, such as O2, to `runs-local/b2/stage-stop` and stops. The operator answers and restarts it with `uv run python scripts/b2/launch.py next`.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes under "Later" in the audit log, not into code.
- Write the least code that meets the brief's acceptance rules. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test. A review fix extends an existing test. One-off scripts get no tests.
- Add no option, flag, setting, abstraction or process code that the plan does not name.
- The fast check holds a line budget ratchet and a scope fence. The approval record gives the budgets, and each brief in `docs/b2/briefs/` lists the paths its branch may touch.

## Roles

- **Lead:** One long-lived session. It plans, briefs, starts subagents, merges into `b2`, and keeps the board, the audit log and `blocked.md`. It never writes product code. Its persona is `.claude/personas/lead.md`.
- **Watcher:** A plain script with no model. It writes the B1 done marker, resumes or nudges the lead, and logs stalls to `runs-local/b2/watcher.log`. It leaves the lead alone while the stage stop marker `runs-local/b2/stage-stop` exists.
- **Builder, reviewer, question author, key checker:** These are subagents in `.claude/agents/`. Builders and authors cannot start subagents. The reviewer is read only.
- **GPT author and key checker:** Codex does this half. Only the lead runs it, through `scripts/b2/codex-run.sh`.

## Questions and blocks

- There are no dialogs and no sem1. The lead decides every block itself, logs the call on the board and carries on. Only a hard limit under Stop rules goes to `docs/b2/blocked.md`, as one entry. Work goes on in every track that does not depend on it.
- The approval counts as the discussion for every fix inside the approved plan. A fix that changes scope is the lead's call, logged on the board.
- Never edit memory, user settings or any setup file pinned in the approval record.

## Stop rules

The lead stops a track and writes one `blocked.md` entry only for these hard limits, as Lead autonomy in `.claude/personas/lead.md` gives them: spend over a cap; a new dependency or a live action not on the approved list; warehouse 1ad956697a680c71; secrets; sealed eval questions; a deploy not on the approved list, or any teardown; Codex login renewal; and editing pinned files. It decides everything else and logs the call on the board.

## Never

- Aura is never paused. Warehouse `1ad956697a680c71` is never touched. No teardown, no grant to a new principal and no resource delete.
- Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- Never push `main`, force push, delete a remote branch, or delete a tag. The tag never moves after B2.a starts.
- Never write in the main checkout at `~/projects/neo4j-field/semantic-pharma`. B1 runs there.

## Permissions

- Every session runs in the `dontAsk` mode with only the project and local settings. An action the allow list names runs. Any other action is denied at once and never prompts.
- The allow list and the guard hook guard against accidents, not intent. They read command text, so they cannot stop a determined workaround. The live boundary is that no credentials are in reach of a session, plus the fixed live scripts in `scripts/live/`.
- A denied command is a finding, not a puzzle. Never retry it another way. Report it, or log it on the board.
- Do not use `rtk` commands. The user-level `CLAUDE.md` imports `RTK.md`, but RTK is off in B2.
- Python runs only the fixed scripts in `scripts/b2/` and `scripts/live/`, as `uv run python scripts/b2/<script>.py`, plus the checks through `uv run`. There is no open `uv run python`. The two authors run `duck.py` and `check_questions.py` with the author venv, in the exact shapes their agent files give.
- Write files with the Edit and Write tools, not with shell redirects.
- Run git in the worktree you are in. Do not use `git -C` or `git --no-pager`. The launch env already sets `PAGER=cat`.

## Paths

- **Lead worktree:** `~/projects/neo4j-field/semantic-pharma-b2`, on branch `b2`.
- **Builder and reviewer worktrees:** `~/projects/neo4j-field/semantic-pharma-b2-wp/agent-<id>`, one per subagent. The WorktreeCreate hook `.claude/hooks/make_worktree.py` makes each one, detached at the `b2` tip, when the lead starts the subagent. A builder then runs `git switch -c wp/<name>`.
- **Author view:** `~/projects/neo4j-field/semantic-pharma-b2-wp/author-view`, made with `uv run python scripts/b2/worktree.py author`. It is a plain copied folder, not a git worktree. It holds only the business spec, the data dictionary, the author examples, the data, `duck.py` and `check_questions.py`.
- **Author venv:** `~/projects/neo4j-field/semantic-pharma-b2-wp/author-venv` holds only `duckdb`, `sqlglot`, `pydantic` and `pyyaml`. It is not the project venv.
- **Scratch:** `~/projects/neo4j-field/semantic-pharma-b2-scratch` holds run and probe logs and the B1 markers.
- **Sealed question area:** `~/projects/neo4j-field/semantic-pharma-b2-sealed` sits outside git. The question author uses only `question-author/`, the key checker only `key-checker/`, and Codex only `codex/`. Builders and reviewers never read it.

## Library first

- Before writing a parser, client, retry loop, tokenizer or config reader, search the vendor SDKs and PyPI for a maintained library. Record what you found in the report.
- Use the Databricks SDK for Databricks auth. Read `~/.databrickscfg` profiles only through `pharma_settings/databricks_profiles.py`.
- Do not parse `az` or `fab` text output. Use an SDK or REST API, or request JSON output and validate it.
- A new dependency outside the library plan in `langgraph.md` is a stop rule.

## Typed boundaries

- Values that pass between modules have declared types. Use frozen dataclasses for internal values and Pydantic models where outside data enters the code.
- Do not pass `dict[str, Any]` between modules in new code.
- A failed read raises an error. Never return an empty value that looks like "not found".
- Load the `python-focus` skill before writing or changing Python. Load `no-emdash` before writing docs.

## Tests and checks

- Write the acceptance rules and a failing test before the code. Use a recorded fixture for anything that calls a live service.
- The gate is the local fast check plus a green CI run on the pushed tip. The local check is `uv run python scripts/b2/fast_checks.py < /dev/null`. It runs ruff check, the format check, strict mypy on the kit folders, the import contracts, the line budgets and the scope fence. It runs no pytest. The CI test shards run the full suite on the pushed tip. It writes `.fast-checks.txt`. Exit 3 means no check slot came free, so run it again.
- CI runs every check and the whole suite on each push of `b2` or a `wp/<name>` branch. Full mypy runs only in its stage mypy job, on a `b2` push that adds or changes a file in `docs/b2/stages/`. `uv run python scripts/b2/ci_wait.py <branch> <full sha> < /dev/null` waits for that run and prints the result. It has its own deadline, so run it in the background with no `timeout`. Exit 0 is green, 1 is red, 3 is no run found and 124 is no result in time. Never pass `--full`, because CI runs the whole suite.
- A test checks behavior, not only that IDs or keys exist.
- Do not add a regex to handle one more answer wording.
- Docker tests wait until B1 ends. Run one container at a time, after `docker ps` shows none.

## Git

- Stage by path: `git add <file>`, then `git commit`. Never `git add -A`, `git add .` or `git commit -a`.
- The lead's worktree stays on `b2`. Lead commits on `b2` hold only `docs/`, plus `eval/questions/` for the C-5 import. Every other change goes through a `wp/<name>` branch, a review and a merge.
- The lead pushes `b2` and a builder pushes its own `wp/<name>` branch, both to `origin`, so CI runs. The operator merges and pushes `main`.
- Never stash, hard reset or clean in the lead's worktree. Never run `git gc` or a prune.

## No stalls

A command that waits for input never exits, so no notice ever comes and the session waits forever. Every session and every subagent follows these rules, and every brief copies them:

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- The one exception is `scripts/b2/codex-run.sh`. It applies its own timeout, and a wrapped call does not match its allow rule. `wait_b1.py` also applies its own 8-hour timeout.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- The lead watches its subagents' logs the same way.
- Poll GitHub at most once every 60 seconds. This covers `gh run`, `gh api`, `gh pr checks` and any loop that waits on CI. Every session on this laptop shares one gh account, and that account gets 5,000 core API calls an hour. On 2026-11-29 at 07:16Z another project used them all, so any CI wait would have failed until the reset at 07:35Z. A 30-second poll uses the quota twice as fast as a 60-second one.

## Codex

- The lead runs Codex only through `/Users/ryanknight/projects/neo4j-field/semantic-pharma-b2/scripts/b2/codex-run.sh <author|revise|key|rekey> <brief> [folder] < /dev/null`, in the background and with no `timeout` wrapper. No session runs `ug` or `codex` directly, and the guard hook denies both. Codex works in the sealed `codex/` folder and reads its inputs by absolute path from the author view.
- The run budget is 1 authoring run, 4 revision runs, 2 keying runs and 3 rekey runs. Each run gets 2 attempts, one try and one retry. The script counts the attempts in the sealed budget file and refuses a third one. The audit log records each run.
- A run succeeds only with exit 0, which means the question validator passed on its outputs. A run that exits 0 but fails the validator is a failed attempt.
- An auth failure, exit 5, is the Codex login renewal hard limit. The script checks auth before the run and again after a run that fails. It uses no attempt and never starts the Claude fallback. The script logs it to the watcher log, and the lead copies it into `blocked.md`. Only a model-side failure counts toward the fallback.
- If Codex authoring fails twice on the model side, the Claude author writes the whole GPT half again, in its own sealed folder. Codex still keys those questions if its keying runs work. Only if they fail twice too does a fresh Claude key checker key them, so those keys are same-model keys. Each question's author and key fields record who did it. A Codex keying or rekey run that fails twice sends only that batch to a fresh Claude key checker.
- After each Codex run and each Claude key checker run, the lead runs `/Users/ryanknight/projects/neo4j-field/semantic-pharma-b2/scripts/b2/codex-readcheck.sh`. It prints only paths, never question text.
- The lead copies only the question text into the key checker's folder. A checker never sees the other model's SQL or route key until both keys exist.
