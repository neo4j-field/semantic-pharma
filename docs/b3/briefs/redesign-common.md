# Brief: rules for every B3 redesign lane

The B3 driver wrote this on 2026-12-06 for phase R2 of `docs/b3/b3-improved.md`. Every lane builder and every lane reviewer reads it with their own brief. The lane briefs are `redesign-budget.md`, `knowledge-gaps.md`, `dbx-layer.md`, `neo-layer.md`, `genie-arm.md` and `arms.md`, all in `docs/b3/briefs/`. The reviewer brief is `lane-review.md`.

## What binds you

- **The tool contract:** `docs/b3/tool-contract.md` at `5616cc71`, sha256 `01efed70…`, which seq agreed. Revision 3 adds the output shapes and the places of the 8 shared gap items. Revision 3.1 settles the P4 edge cases, runs certified queries with named parameters, and fixes P2's parameters, tags and constraints. It fixes every tool's name, inputs, outputs, mirror and equality rule, the join path rule, the description map and the G prompt. If your work needs something the contract does not say, stop and report. The driver changes the contract, with seq's check.
- **The plan:** `docs/b3/b3-improved.md`, Decisions 1 to 11 and the lane table. Only the driver edits it.
- **Your brief's paths:** The fast check's scope fence fails any changed path outside your brief's `paths` block. If you need another path, stop and report.

## No pool information [M3, S6]

Never read, list, search or name any of these:
- the sealed folder `semantic-pharma-b3-sealed/` and anything under it;
- the pool `PQ01` to `PQ90`, its keys, the pre-registration pool slot, its tag or its role mix;
- B2's question files, answer keys, run records or `b2-records`;
- `eval/results/b3-cal*`;
- the scratch folder `semantic-pharma-b3-scratch/`.
- the driver's session scratchpad under `/private/tmp/claude-502/`. Never list it.

`docs/b3/b2-diagnosis.md` is allowed and is your evidence source. If a file you open turns out to hold question text or a key, close it, read no further, and report the path.

## Citations

Each layer change cites its source in the commit message: a `b2-diagnosis.md` item, or a contract line such as "contract P4". The lane reviewer checks every citation. A change with no citation does not merge.

## How to build

- **Tests first:** Write the acceptance tests first, see them fail, and commit them before the code. Use fakes or recorded fixtures for anything live.
- **Least code:** Write the least code that meets the acceptance rules. Add no option, flag, setting or env var the brief does not name. Use frozen dataclasses for internal values and Pydantic where outside data enters. Pass no `dict[str, Any]` between modules in new code. A failed read raises an error.
- **Python:** Follow `CLAUDE.md`: PEP 8, type hints on public signatures, the narrowest exception, no silent `pass`.
- **No new dependency:** If one seems needed, stop. That is a hard limit.
- **Size:** Each lane aims at about 400 changed lines. Stop and report if your diff passes the stop line your brief gives.

## Checks

- **While you build:** Run only the tests you changed, by node id: `timeout 600 uv run pytest tests/x.py::test_name < /dev/null`. Never run a whole slow file to check one test, and never run the whole suite.
- **No Docker:** Do not run Docker tests. CI leaves them out too, so the driver runs them locally before it merges a branch that changes them.
- **Before you push:** `uv run ruff check`, `uv run ruff format --check` and `timeout 900 uv run mypy < /dev/null` on the files you changed. Then the fast check, `timeout 1200 uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- **Push and CI:** Push only your branch, with `git push origin op/b3-<name>`. Then run `uv run python scripts/b2/ci_wait.py op/b3-<name> <full tip SHA> --worktree <your worktree> < /dev/null` in the background, and report its result.
- **Rebase:** When the driver tells you lane A has merged, rebase with `git rebase b3`, using the local ref, because `git fetch` is denied. Rebuild any compiled output and run your tests again.

## Report

End with a report that gives:
- each acceptance rule and the test that checks it, by node id;
- your commits, each with its citation;
- the fast check's line counts for each package you changed;
- every stop, denied call or open question.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets. The live steps belong to phase R4, which the driver runs.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Other trees:** Never write to, commit in, or run git against the main checkout, `main`, `b2`, `b2-start`, another lane's worktree or another lane's branch.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config, start a git gc, force-push or push any branch but your own. Stage by path, with `git add -- <paths>`. End each commit message with the co-author line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Settings:** Never edit `.claude/`, `CLAUDE.md` or any permission setting.
- **Guard:** The guard refuses a bare `eval` path argument, so use a full path. A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray `cat` or prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run python x.py < /dev/null`. It is at `/opt/homebrew/bin/timeout`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`, so an unset variable raises an error instead of reading input.
- Never prompt. Use `GIT_EDITOR=true`, `git --no-pager`, `PAGER=cat` and `-y` flags.
- Run and probe scripts write one line per step to a log file in your worktree's ignored `runs-local/` folder. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
