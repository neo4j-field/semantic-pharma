# Brief: audits

Four read-only audits, one `reviewer` subagent per theme, asked for by the user at about 23:49Z. The lead wrote this brief at 2026-11-29T23:59Z. Each audit gives findings only. Fixes go to the next session's backlog, and olliz triages them. No branch, no edit and no commit comes from an audit.

## Scope

- **The code:** `src/pharma_eval/` and `src/pharma_semantic/`, plus `scripts/live/`. The B3 changes are `git diff e651856963897e3c469c53608c392f6f1c5760d4...<b3 tip> -- src scripts`, and they come first. Older code in those folders is in scope too.
- **The design docs:** `docs/b3/benchmark-design.md`, `docs/b3/preregistration.md`, `docs/b3/b2-diagnosis.md`, `docs/evaluation.md` and `docs/plans/b3-plan.md`. They are in scope for theme 4 only.
- **Never read:** the B3 sealed area, Codex logs, `eval/results/p0/`, anything under `runs-local/`, `docs/b2/`, the B2 tree, `b2` or `b2-start` refs, B2 records, B2's sealed folder, question files or answer keys, and `semantic-pharma-b3-scratch/`. Never run git against `b2` or `b2-start`.

## Themes

1. **parsing:** Custom parsing of return data where an SDK or library should do it. Look for hand-split strings, regexes over model or API output, `json.loads` of SDK responses into dicts, and text parsing of CLI output. Name the SDK type or library call that should replace each one.
2. **types:** Values passed between modules with no frozen dataclass or Pydantic model, such as `dict[str, Any]`, bare tuples, `Any` returns and untyped YAML or JSON loads. `CLAUDE.md` "Typed boundaries" is the rule.
3. **agent-libraries:** Places that do not use the agent libraries, such as the Anthropic SDK's streaming helpers, typed content blocks, tool runner or retries, or the Claude Agent SDK, where hand-written loops, clients or retry code are used. Say for each whether the swap would change a pinned arm's behavior, because W, D and N are pinned whole.
4. **benchmark-design:** The overall benchmark design: the arms, the families and tests in the pre-registration, the question pool rules, the scoring and the report. Look for confounds, leaks between dev and scored questions, unequal treatment of arms, metrics that cannot show what they claim, and gaps between the design docs and the code.

## Each finding

- **Where:** `file:line`.
- **What is wrong:** One or two sentences, with the input or state that shows it.
- **Fix:** A proposed fix in one or two sentences.
- **Size:** An estimate in changed lines.
- **Severity:** MUST means a validity risk to the scored batch. SHOULD and NIT are for the rest.
- **Tag:** Tag each finding "B3 change" or "older code", by whether the line is in the B3 diff above. This is olliz's NIT of about 00:02Z, for theme 2 on.

Rank findings most severe first, at most 15 per theme. A finding you cannot show is dropped or marked as a question. Your report is the whole output: the lead writes it to `docs/b3/audits/<theme>.md` word for word. End with one line on what you did not check, then your worktree path from `git rev-parse --show-toplevel`.

## How to work

- Claude Code starts you in your own worktree, detached at the `b3` tip. Run plain git, with no `cd` and no `git -C`.
- Read-only commands only. Run no tests, no fast check and no `uv run` script.
- **Command shapes:** One command per call, with no `;`, `&&`, `|`, loops, `$()`, `$?` or shell variables. Write each path out. The tool result shows `Exit code N` on a failure, so never add `echo`. Use the Grep tool for context lines and counts, `git show <ref>:<path>` for another ref, `jq` for JSON and `ps -o pid,etime,stat,command` with no other flags.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** No Docker tests, because the full suite runs in CI. Keep the load light, and run only your own test file.
- **B2 and MAIN:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files or answer keys, the B3 sealed area, or `semantic-pharma-b3-scratch/`.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-<name>`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument, so use a full path. A denied command is a finding. Report it, and do not retry it another way.

An audit reviewer runs no tests and pushes nothing, so the test and push lines above hold with nothing to run.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it.
- **Keep the implementation simple and in scope:** This brief is the whole scope. A fix that adds an option, flag, setting or abstraction the plan does not name is not a fix to propose.
