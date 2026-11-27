# Runbook: B2

This file is the operator's checklist for B2. B2 has one lead Claude Code session, one watcher script, and the subagents and Codex runs the lead starts. The plan is `docs/plans/fix-benchmarking-plan.md`. This runbook follows the kit at `b2` tip `0557b91`. Where the plan and the kit differ, the kit wins, and "Plan vs kit" at the end lists each difference.

## Names used below

- **`KIT`:** `KIT` is the lead's worktree, `/Users/ryanknight/projects/neo4j-field/semantic-pharma-b2`, on branch `b2`. Every launch command runs from its root.
- **`MAIN`:** `MAIN` is the main checkout, `/Users/ryanknight/projects/neo4j-field/semantic-pharma`. B1 runs there, so no B2 command writes in it.
- **`SCRATCH`:** `SCRATCH` is `/Users/ryanknight/projects/neo4j-field/semantic-pharma-b2-scratch`. It holds the B1 done marker `b1-done`, `wait_b1.log`, the check slots and the run and probe logs.
- **`SEALED`:** `SEALED` is `/Users/ryanknight/projects/neo4j-field/semantic-pharma-b2-sealed`. It holds the question folders, the Codex briefs, the Codex logs and the Codex budget file. It sits outside git.
- **`WP`:** `WP` is `/Users/ryanknight/projects/neo4j-field/semantic-pharma-b2-wp`. It holds the builder worktrees, the author view and the author venv.
- **State folder:** `KIT/runs-local/b2/` holds `lead-session-id`, `watcher.log` and the stop marker `stage-stop`. It is git-ignored.
- **Lead records:** `KIT/docs/b2/board.md`, `KIT/docs/b2/audit-log.md` and `KIT/docs/b2/blocked.md` are the lead's records. Stage reports go in `KIT/docs/b2/stages/`.

## Rules for every paste block

- **Where:** The operator runs every block in their own terminal, never from a Claude session.
- **No stalls:** Every command ends with `< /dev/null`. Anything that can pass a minute runs inside `/opt/homebrew/bin/timeout`. Exit code 124 means it timed out, so report it.
- **No prompts:** Git commands use `git --no-pager`, `GIT_EDITOR=true` and `PAGER=cat`. Pushes also set `GIT_TERMINAL_PROMPT=0` and `GIT_SSH_COMMAND="ssh -o BatchMode=yes"`, like the lead's launch env.
- **Shared git folder:** `KIT` shares `MAIN`'s `.git`, where B1 runs. So every operator git command in `KIT` passes `-c gc.auto=0`, as the launch env does for the lead.
- **Shell scripts:** A paste block is a set of single commands for an interactive shell, so it does not run `set -e`. Any shell script file you write for B2 starts with `set -euo pipefail`.
- **Holdout:** Never print the Codex event logs, the Codex session transcripts, the sealed question folders or the lead's transcripts. They hold question text.
- **Secrets:** Never print `~/.claude/ucode-settings.json`, `.env` files, `~/.databrickscfg` or the environment.

## 1. Before the first stage

Do these in order. Each one is done once.

### 1.1 Decide the open items

These come from "Where things stand" in `docs/plans/b2-away-notes.md`. Decide each one before the approval, because some of them change pinned files.

- **ucode settings check:** Done. You approved both parts on 2026-11-27. `approval.md` lists the key paths, and `launch.py` checks the flag settings file and the OS-managed file at every launch.
- **ucode settings content:** Check yourself that nothing in `~/.claude/ucode-settings.json` would be a problem if a session read it. No session has read its values.
- **Live script bodies:** Decide the C2 question. If you want to see each live script body before it first runs, that becomes a `blocked.md` stop before each live step, and the lead must be told.
- **C-12 and finding 10:** Rule on the distinct-needs scope of 40 or 48 questions, and on exact validator rules in brief sections 5.1 and 5.2. Both change the brief or the proposal.
- **Smoke leftovers:** Delete the `wp/smoke` worktree and branch. Section 7 gives the commands. The away notes also name `b2-smoke-*` branches, but none showed on `origin` at the last fetch.
- **Throwaway push:** Done. `b2-smoke-push` was pushed with no prompt, and you deleted it on 2026-11-27.
- **Stale test on main:** The one-line fix at `tests/scripts/test_run_scripts.py:1103` goes on main only after B1 ends.
- **Plan copy:** The plan on `b2` is one step behind `MAIN`'s copy, and the lead reads the `b2` copy. Re-copy it with a docs-only commit if you want them to match.
- **Design draft:** The lead's Phase 2 starts from `docs/plans/b2-design-draft.md`. That file is untracked in `MAIN` and is not on `b2`. See "Open questions".
- **Audit log entries:** The away notes hold two entries, dated 2026-11-27, for the lead's audit log. `setup` creates the audit log, so the lead never sees them unless they reach `b2`. See "Open questions".

### 1.2 Check the pins

This check works before the approval. Each pinned line must print `OK`.

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
git -c gc.auto=0 --no-pager rev-parse --abbrev-ref HEAD < /dev/null
git -c gc.auto=0 --no-pager status --short < /dev/null
grep -E '^[0-9a-f]{64}  ' docs/b2/approval.md < /dev/null | shasum -a 256 -c -
ls tests/scripts/test_b2_*.py < /dev/null
```

- **Branch:** The first line must say `b2`.
- **Tree:** The status must be empty.
- **Pins:** All 27 lines must end in `OK`. The launch script also refuses a `tests/scripts/test_b2_*.py` file with no pin line, so the five test files listed must each appear in the pin block.
- **No `.env`:** `KIT` must hold no `.env` file. `setup` refuses if one exists.

### 1.3 Approve the record

The launch script needs the exact line `**Status:** APPROVED` in `docs/b2/approval.md`. Read the record and the setup files first.

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
sed -i '' 's/^\*\*Status:\*\* NOT APPROVED$/**Status:** APPROVED/' docs/b2/approval.md < /dev/null
grep -nx '\*\*Status:\*\* APPROVED' docs/b2/approval.md < /dev/null
git -c gc.auto=0 --no-pager diff -- docs/b2/approval.md < /dev/null
git -c gc.auto=0 add docs/b2/approval.md < /dev/null
GIT_EDITOR=true git -c gc.auto=0 commit -m "Approve the B2 kit" < /dev/null
```

- **Expected:** The grep prints line 3. The diff shows only the status line.
- **Signing:** The launch env turns off commit signing for sessions only. If your own git signs commits, the commit uses your signing setup.

### 1.4 Push `b2`

The away notes call this push optional, but the CI job needs it. `.github/workflows/b2.yml` runs `git branch -f b2 origin/b2` on every `wp/*` push, so without `origin/b2` every builder's CI run fails. The lead needs a green run before any review.

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND="ssh -o BatchMode=yes" /opt/homebrew/bin/timeout 120 git -c gc.auto=0 --no-pager push origin b2 < /dev/null
```

### 1.5 B1 and the wait

- **Launch during B1:** The lead may start while B1 runs. Offline work runs beside B1, with at most 4 builder or author subagents at once.
- **B1 done marker:** The watcher writes `SCRATCH/b1-done` when `MAIN/runs-local/set-1/B1.console` ends in `exit 0` and `scripts/runs/phase-check.sh` with `PHASE=B1` and `SCRATCH=runs-local/set-1` exits 0 and prints `ALL PASS`.
- **What waits for the marker:** The guard hook blocks every live script until the marker exists. Docker tests wait for B1 too. After the marker, the subagent limit rises to 6.
- **The lead's wait:** The lead runs `uv run python scripts/b2/wait_b1.py < /dev/null` in the background. It logs one line a minute to `SCRATCH/wait_b1.log`. It exits 0 on the marker, 1 on a new B1 stop line and 124 after 8 hours. After 1 or 124 the lead starts it again.
- **ug token cache:** The plan's check that B1's `azure-rk-knight` profile does not share the token cache ug refreshes is still open. If it does share it, hold Codex runs until B1 is done.

## 2. Launch

### 2.1 Setup

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
/opt/homebrew/bin/timeout 300 uv run python scripts/b2/launch.py setup < /dev/null
```

- **Checks:** `setup` checks that `KIT` is on `b2`, has no `.env`, says APPROVED and matches every pin. It also checks that ug is the pinned version and that `~/.claude/ucode-settings.json` and the OS-managed `/Library/Application Support/ClaudeCode/managed-settings.json` hold only the key paths the record lists.
- **Creates:** It makes `WP` and `runs-local/b2/`, and writes the first lines of `docs/b2/board.md` and `docs/b2/audit-log.md` when they do not exist.
- **Success:** It prints `setup ok: on b2, no .env, 27 pinned hashes match` and exits 0.
- **Refusal:** It prints `setup refused: <reason>` and exits 1. Exit 2 means a bad command word.

### 2.2 Start

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
/opt/homebrew/bin/timeout 120 uv run python scripts/b2/launch.py start < /dev/null
/opt/homebrew/bin/timeout 120 uv run python scripts/b2/launch.py status < /dev/null
```

- **Checks:** `start` runs the same checks as `setup`.
- **Watcher:** It starts `scripts/b2/watcher.py` in the detached tmux session `b2-watcher` and prints `watcher: started`.
- **Lead:** It starts `/Users/ryanknight/.local/bin/ug claude` in the detached tmux session `b2-lead`, with cwd `KIT`. ug checks the Databricks login, then execs `claude` in the same process. It prints `lead: started in tmux session b2-lead, session id <uuid>` and writes the id to `runs-local/b2/lead-session-id`.
- **Lead flags:** ug adds `--settings ~/.claude/ucode-settings.json`. The launch script passes every other flag after `--`, so ug reads none of them. The lead runs with `--setting-sources project,local`, the persona `.claude/personas/lead.md`, model `opus`, effort `high`, `--permission-mode dontAsk` and `--add-dir` for `WP`. Its env sets `GIT_TERMINAL_PROMPT=0`, ssh batch mode, `GIT_EDITOR=true`, `PAGER=cat`, no gpg signing and `gc.auto=0`.
- **Settings sync:** When the flag settings file differs from the OS-managed file, ug would ask for a sudo password in the `b2-lead` pane, and the lead would wait there. So `setup`, `start` and every resume refuse with `the flag settings file and the managed settings file differ`. To fix it, run `ug claude` once in your own terminal, answer its sudo prompt, exit Claude, then run the command again.
- **Import dialog:** Your user `CLAUDE.md` imports `~/.claude/RTK.md`, so the first launch stops at Claude Code's "Allow external CLAUDE.md file imports?" dialog. Answer it once right after `start`. Run `uv run python scripts/b2/launch.py attach < /dev/null`, choose not to allow the import, then detach with `Ctrl-b d`. B2 runs without RTK, and the B2 `CLAUDE.md` says not to use `rtk`. Claude saves the answer for the project, so a resume should not ask again. If a resume does, the watcher's idle nudge shows it, and you answer it the same way.
- **Kickoff:** The first prompt tells the lead to read `CLAUDE.md` and the plan, then start Phase 2.
- **Repeat:** A second `start` leaves a running watcher alone. It never starts a second lead. It prints `lead: started before and running` or `not running; use resume or status`.
- **Status:** A good status prints `lead: alive <uuid>`, `watcher: alive` and a recent `last activity`. The board counts its table header as 1 entry.
- **Watcher log:** `runs-local/b2/watcher.log` starts with a `watcher: started` line.

### 2.3 Look at the lead

`launch.py attach` opens the `b2-lead` tmux session in your terminal. It needs a terminal, so it cannot take `< /dev/null`, and it is the one command here without it. Run it in your own terminal as `uv run python scripts/b2/launch.py attach` from `KIT`. Detach with the tmux detach key, which is Ctrl-b then d by default. Never press Ctrl-c in the lead's pane.

## 3. During a stage

### 3.1 The watch block

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
/opt/homebrew/bin/timeout 120 uv run python scripts/b2/launch.py status < /dev/null
tail -n 20 runs-local/b2/watcher.log < /dev/null
ls docs/b2 docs/b2/stages < /dev/null
tail -n 30 docs/b2/audit-log.md < /dev/null
cat docs/b2/blocked.md < /dev/null
tail -n 3 /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2-scratch/wait_b1.log < /dev/null
ls -l /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2-sealed/codex-logs < /dev/null
cat /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2-sealed/codex-budget.tsv < /dev/null
git -c gc.auto=0 --no-pager log --oneline -15 b2 < /dev/null
```

- **Status:** `status` prints the lead and watcher state, the last change to the lead's transcript or subagent files, any stop marker, and the `blocked.md` and board rows.
- **Watcher log:** The watcher, the Notification hook and `codex-run.sh` all write here. The lead copies each new line into `blocked.md`.
- **`blocked.md`:** The lead creates it with its first entry, so it may not exist early on. Each entry is one question, block or stop.
- **Board:** The board has one row per open branch, with its track, brief, owned paths, state, tip and review round.
- **Audit log:** The audit log holds one or two lines per ruling, phase start or end, and Codex run.
- **Codex logs:** List the Codex logs for size and time only. Never open them.
- **Codex budget:** `codex-budget.tsv` has one row per attempt: stamp, task, exit code, brief path and log path. It holds no question text.
- **Merges:** Each merge on `b2` names the branch, the reviewed tip, APPROVED and the CI run.

### 3.2 Desktop notices

The watcher's notices carry the title `B2`. The Notification hook's notices carry the title `B2 <kind>`, where the kind comes from Claude Code.

| Notice | Meaning | What to do |
|---|---|---|
| `B1 done: phase check ALL PASS, wrote the B1 done marker` | The live track may start. | Nothing. |
| `B1 console ends in exit 0 but phase check exit <n>` | B1 ended but its check failed, so no marker. | Follow the B1 runbook. Live work stays blocked. |
| `B1 stop: the console ends in 'exit <n>'` | B1 stopped. | Follow the B1 runbook. The lead logs it and waits again. |
| `stage <name> done` | The lead wrote the stop marker. | Go to section 5. |
| `stop: the lead died 3 times in an hour, so no more resumes` | The watcher will not resume the lead again. | Go to section 6.1. |
| `stall: <path> has no new line for <n> minutes` | A log held open by a process has not changed for 10 minutes. | Go to section 3.3. |
| `B2 <kind>` | Claude Code raised a notification in some session. | Read the line in `watcher.log`. A permission prompt means a hole in the setup, so stop the lead and fix it before going on. |

The watcher logs a nudge or a resume without a notice. So read `watcher.log` at each check.

### 3.3 Stalls

- **What counts:** A run, probe or Codex log that a process holds open and that is unchanged for 10 minutes is a stall. The watcher checks `SCRATCH/**/*.log` and `SEALED/codex-logs/*.jsonl` every 5 minutes, and it skips logs older than 24 hours.
- **An idle lead:** The lead is idle when its transcript and subagent files are unchanged for 30 minutes and it runs no shell child. The watcher then types the fixed nudge into `b2-lead`. A lead in a Bash tool call or a background wait is not nudged.
- **A stuck lead:** If `status` shows `last activity` older than 1 hour and `watcher.log` shows no nudge, the lead may be in a hung shell call. Attach and look.
- **Who acts:** The lead copies each stall line into `blocked.md`, checks the process with `ps -o pid,etime,stat,command` and stops it with TaskStop. Give it one watcher tick of 5 minutes to do so.
- **Codex runs:** A Codex run has its own hard timeout of 7200 s for authoring and 3600 s for the rest, plus a 60 s kill. Let it end on its own.

To find the process yourself:

```bash
lsof -t -- <path-from-the-notice> < /dev/null
ps -o pid,etime,stat,command -p <pid> < /dev/null
```

If the lead does not act and the process is not a Codex run, stop it with `kill <pid>`, then tell the lead with the send block in section 6.4.

## 4. The agents

The lead starts only these four agent types. The guard hook blocks every tool call from any other agent type, built-ins included. All of them inherit `dontAsk` and the project rules.

- **Builder:** The lead starts a builder in the background, one per brief, after it makes the worktree with `uv run python scripts/b2/worktree.py builder <name>`. A builder writes only in `WP/<name>` on `wp/<name>`, within the paths its brief lists. It never edits `.claude/`, `CLAUDE.md`, the approval record or the pinned scripts. It commits by path, runs `fast_checks.py`, merges `b2` when `b2` has moved on, and pushes only its own branch. It waits for CI with `ci_wait.py`. The lead checks the tip with `git rev-parse`, checks that `.fast-checks.txt` starts with that tip and `tree: clean` and ends with `CLEAN`, and runs `ci_wait.py` for a green CI run.
- **Fast check scope:** Locally, `fast_checks.py` runs pytest only on the test folders for the paths that changed, plus the root tests and the `test_b2_*` tests. `.fast-checks.txt` names the scope on its third line. A change under `src/`, to `pyproject.toml`, `uv.lock`, the root conftest, the fixtures or an unmapped path leaves the whole suite to CI. CI runs it in 5 shards on every push of `b2` or a `wp/` branch. To see a tip's CI result yourself, run `uv run python scripts/b2/ci_wait.py <branch> <full sha> < /dev/null` from the b2 worktree. To run the whole suite locally, add `--full` to `fast_checks.py`. Agents never do.
- **Reviewer:** The lead starts a fresh reviewer for each review round. It gets the brief, the branch, the tip, the worktree and the merge base, and never the builder's summary. It is read only: Read, Grep, Glob and Bash for git reads and `uv run pytest` on the touched tests. It never reads the sealed area. It returns `APPROVED` or `CHANGES REQUESTED`. After 2 fix rounds the lead merges as is, cuts scope or drops the branch.
- **Question author:** The lead starts it for the Claude half, and for the rest of the GPT half if Codex fails twice. It reads only the author view at `WP/author-view` and writes only `SEALED/question-author/`, with the Write tool. It runs only `duck.py` and `check_questions.py` with the author venv, in the exact shapes its agent file gives, and runs no git. The lead checks it with the question validator and `codex-readcheck.sh`, which checks its duck read logs.
- **Key checker:** The lead starts it to key the GPT half from the question text and the business spec. It reads the author view and `SEALED/key-checker/`, and writes only there. The lead writes its inbox under `keycheck/inbox/` with only the id, role, purpose and question text. It never sees the other model's SQL or route key until both keys exist. The lead runs `codex-readcheck.sh <checker transcript>` after each run.
- **Codex:** Only the lead runs it, through `KIT/scripts/b2/codex-run.sh <author|revise|key|rekey> <brief> [folder] < /dev/null`, in the background and with no `timeout` wrapper. The brief sits in `SEALED/briefs/`, and the folder sits under `SEALED/codex/`. The run budget is 1 author, 4 revise, 2 key and 3 rekey runs, with 2 attempts each. The lead runs `codex-readcheck.sh` after each run. It prints only paths, and a `FLAGGED` line becomes a `blocked.md` entry.

Codex exit codes:

| Exit | Meaning |
|---|---|
| 0 | Success: Codex exited 0, the final message is not empty and the validator passed. |
| 2 | Refused before the run: bad input, a changed ug or Codex version, the managed config, or a missing validator or author venv. |
| 3 | Refused by the budget. |
| 4 | Codex exited 0 with an empty final message. |
| 5 | Infra stop: `ug auth-token` failed or took over 120 s. No attempt is used. |
| 6 | The validator failed on the outputs. |
| 124 | The run timed out. |

## 5. Stage end and next stage

- **Time box:** A stage aims for 4.5 hours and ends by 5 hours from its kickoff. If no `stage <name> done` notice comes by about 5.5 hours, run the watch block.
- **Stop marker:** The lead writes the stage name to `runs-local/b2/stage-stop` and stops. A name is `O` or `L` and a number from 1 to 99, such as `O2` or `L5`. While the marker exists, the watcher never resumes or nudges the lead.
- **Stage report:** The lead commits `docs/b2/stages/stage-<name>.md` on `b2`. It lists what merged, what is in flight, spend against each cap, the open `blocked.md` entries and the next stage's planned work. It holds no question text, keys or SQL.

Read the stage end:

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
cat runs-local/b2/stage-stop < /dev/null
cat docs/b2/stages/stage-$(cat runs-local/b2/stage-stop < /dev/null).md < /dev/null
cat docs/b2/blocked.md < /dev/null
cat docs/b2/board.md < /dev/null
git -c gc.auto=0 --no-pager status --short < /dev/null
```

- **What to check:** Check spend against each cap, every open `blocked.md` entry that needs you, and that the tree is clean.
- **Before `next`:** Give any go or ruling the lead needs. Send it after `next`, with the send block in section 6.4, so the lead reads it in the new stage.

Start the next stage:

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
/opt/homebrew/bin/timeout 120 uv run python scripts/b2/launch.py next < /dev/null
/opt/homebrew/bin/timeout 120 uv run python scripts/b2/launch.py status < /dev/null
```

- **What `next` does:** It reads the marker, refuses unless it holds a stage name, and removes it. If the lead process is alive, it types the kickoff into `b2-lead` and prints `lead: sent the kickoff after stage <name>`. If not, it resumes the session with the kickoff and prints `lead: resumed session <uuid> in tmux session b2-lead`.
- **Kickoff:** The kickoff tells the lead to read the board, the audit log, `blocked.md` and the last stage report, then go on with the plan.
- **Refusal:** With no marker it prints `next refused: no stage stop marker; the lead has not ended a stage` and exits 1.
- **No new approval:** A stage start is a go to continue. It changes no cap.

## 6. Resume, stops and recovery

### 6.1 The lead process died

- **Watcher resume:** When no `claude` process holds the lead's session id, the watcher runs `launch.py resume` within 5 minutes. It logs `no lead process, ran launch.py resume, exit <n>`.
- **Lead in ug:** A ug process that holds the session id is a lead still starting, so the watcher does not resume it. It logs `the lead is starting under ug, pid <n>, so no resume`. If the same ug process is there at the next check, it logs and notices `stop: the lead's ug process <n> has not started claude`. Attach to see the pane.
- **Resume cap:** The watcher resumes at most 3 times in an hour. On the fourth death it logs and notices a stop, and it never resumes again until the watcher itself restarts.
- **After the cap:** Find the cause first. Read `watcher.log` and attach to see the pane. Then restart the watcher with the block below. The new watcher resumes the lead within 5 minutes.

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
/opt/homebrew/bin/tmux kill-session -t b2-watcher < /dev/null
/opt/homebrew/bin/timeout 120 uv run python scripts/b2/launch.py start < /dev/null
```

### 6.2 Manual resume

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
/opt/homebrew/bin/timeout 120 uv run python scripts/b2/launch.py resume < /dev/null
```

- **What it does:** `resume` kills a leftover `b2-lead` tmux session and resumes the same session id with the fixed nudge text. It does not check the pins. It does check the ug version and the key paths of both settings files, because ug rewrites the flag settings file at each launch.
- **Refusal:** It refuses with exit 1 while a lead process holds the session id, so two leads never share one conversation.
- **Stop marker:** Use `next`, not `resume`, when a stop marker exists. `resume` ignores the marker.

### 6.3 Crash, reboot or timeout

- **Watcher gone:** If `status` says `watcher: not running`, run `launch.py start`. It restarts only the watcher.
- **Both gone:** After a reboot or a tmux crash, run `launch.py start`. The watcher then resumes the lead within 5 minutes. If a stop marker exists, run `next` instead of waiting.
- **Exit 124:** Exit 124 on one of your commands means `timeout` stopped it. Report it, run `status`, and run the command once more.
- **Wait timeouts:** `wait_b1.py` exits 124 after 8 hours, and the lead starts it again. A Codex 124 is a failed attempt, and the lead may retry the same brief once.
- **Refusals:** `start` or `setup` refused with a pin mismatch means a pinned file changed. Stop. Do not re-pin without a review and a new approval.

### 6.4 Send the lead a go or a ruling

The lead takes work only from the plan and the operator's own words in its session. Type a go into the lead's pane by attaching, or send it with this block. It uses the same `send-keys` form the kit uses for the nudge.

```bash
/opt/homebrew/bin/tmux send-keys -t b2-lead -l "Operator: <your go or ruling, naming the blocked.md entry>" < /dev/null
/opt/homebrew/bin/tmux send-keys -t b2-lead Enter < /dev/null
```

Send it only while a stage runs and the lead process is alive.

### 6.5 Stops that wait for you

- **`blocked.md` entries:** A stop rule stops one track and leaves one entry. The other tracks go on. Entries that need you include a cost past a cap, a live action or a dependency not on the approved list, a change outside `docs/` after B2.a starts, a second pilot ceiling or floor, a second P0 failure, a section that fails its go rules twice, a live step that fails twice and a review still open after 2 fix rounds.
- **Reserve rule:** The $50 reserve covers one pilot rerun, one P0 rerun or one resume. A pilot rerun after a ceiling or a floor uses it. Once the reserve is used, a P0 rerun or a resume waits for your go on its `blocked.md` entry.
- **Caps:** The caps are $6 for the B1 re-score, $15 for the dev pilot, $25 for P0, $60 each for B2.a and B2.b, $20 for the second model and the $50 reserve, $236 in all. Codex spend is billed on the `aws-partner-rk` workspace, outside the $236.
- **Codex infra stop:** Exit 5 means Databricks auth for the AI Gateway failed. Renew the auth in your own shell, then tell the lead with section 6.4. The run used no attempt.
- **Codex version change:** A refusal for a changed ug or Codex version waits for your re-approval. A `launch.py` refusal for a changed ug waits the same way. The pinned versions are `0.1.0+161.gf26daf3` and `codex-cli 0.172.0`.
- **Budget FAIL on `b2`:** When the merged branches together pass a line budget, the lead does not push `b2`. The next branch for that package cuts lines.

## 7. Operator-only actions

- **Pushes:** The lead pushes `b2` and builders push their own `wp/<name>` branches. Every other push is yours: `main`, any tag such as `b2-start`, the first push of `b2` and the throwaway smoke push.
- **Main:** You merge the final `b2` SHA into `main` and push it. No session does.
- **Approvals:** You approve the record, any re-pin, a ug or Codex version change, a scope change from `blocked.md`, a new dependency, a live action off the list and spend past a cap.
- **Live steps:** The approved live list runs without a new go, from `KIT` on `b2`, only after the B1 done marker. Anything else live or paid needs your go.
- **Branch deletes:** The hook blocks every remote branch delete. The lead deletes merged local `wp/<name>` branches. You delete everything else.
- **ucode settings:** Only you edit `~/.claude/ucode-settings.json`. No session may name it.
- **Databricks auth:** Only you renew it.

Delete the smoke worktree and branch:

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
git -c gc.auto=0 --no-pager worktree remove /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2-wp/smoke < /dev/null
git -c gc.auto=0 --no-pager branch -d wp/smoke < /dev/null
git -c gc.auto=0 --no-pager branch -r < /dev/null
```

## 8. Never do

- **Aura:** Never pause Aura.
- **Warehouse:** Never touch warehouse `1ad956697a680c71`.
- **Docker:** Run one Docker container at a time, only after B1 ends and `docker ps` shows none.
- **Permissions:** Never edit permissions, hooks, agent files or `CLAUDE.md` from a session. You make those changes yourself, then re-pin and re-approve.
- **Resources:** Never tear down, delete a cloud resource or grant to a new principal.
- **B1 marker:** Never write `SCRATCH/b1-done` by hand. It unblocks the live scripts.
- **Codex:** Never run `ug codex` while a B2 Codex run is active.
- **Lead records:** Never edit the board, the audit log, `blocked.md` or the plan while the lead runs. Only the lead writes them.
- **Main checkout:** Never run `uv sync` or a git write in `MAIN` while B1 runs.

## Plan vs kit

- **Wait timeout:** The plan says the wait script runs inside `timeout 28800`. The kit's `wait_b1.py` keeps its own 8-hour deadline and exits 124 itself.
- **Stop marker:** The plan says the marker holds the stage number. The kit needs a stage name such as `O2` or `L5`, and the report is `stage-<name>.md`.
- **Next:** The plan says `next` resumes the lead. The kit types the kickoff into the live `b2-lead` pane when the lead process is alive, and resumes only when it is gone.
- **Idle rule:** The plan says idle means no child process. The kit counts only a `zsh`, `bash` or `sh` child, because Claude Code keeps helper children.
- **Idle note:** The plan says the watcher notes a lead idle for 30 minutes with no background wait. The kit sends the nudge and logs it, with no separate note and no desktop notice.
- **Resume cap:** The plan says the watcher logs a stop and sends a notice after 3 resumes in an hour. The kit also never resumes again until the watcher restarts.
- **B1 marker:** The plan says the marker follows `ALL PASS`. The kit also needs the B1 console's last line to be `exit 0` and the check to exit 0.
- **Stall scope:** The plan names the run and probe logs in scratch. The kit also covers the sealed Codex event logs, counts only logs a process holds open and skips logs older than 24 hours.
- **Main run outputs:** The plan's deny list allows the B1 status files the watcher names. The kit denies every session all of `MAIN/runs-local/`, and the watcher reads them as a plain script outside the permission rules.
- **Notices:** The plan says the Notification hook fires on a permission prompt. The kit's hook logs and notices every Claude Code notification of any kind.

## Open questions

1. **First CI runs:** The fence reads each brief from `b2`, and CI builds its local `b2` from `origin/b2`. The persona pushes `b2` only after a merge passes the gate. Does the first builder's CI fail its scope fence until the lead pushes a `b2` that holds the brief?
2. **Design draft:** Can the lead read `MAIN/docs/plans/b2-design-draft.md`? The main checkout is not in the settings' extra folders, and `dontAsk` may deny the read. Should the draft go on `b2` in a docs-only commit before launch?
3. **Away-note entries:** Who puts the two 2026-11-27 audit log entries from the away notes into `docs/b2/audit-log.md`, and when?
4. **Launch env:** tmux starts the lead with the tmux server's environment plus the kit's git env. Should the operator launch from a shell that exports no credentials, so none reach the lead?
5. **Stop mid-run:** What happens to a running Codex run or background wait when `launch.py stop` kills `b2-lead`? The kit does not say. Is `stop` safe only at a stage end?
6. **Next failure:** `next` removes the marker before it sends the kickoff. If the send or the resume then fails, the watcher may resume the lead with the nudge text, not the kickoff. Is that acceptable?
7. **Operator go channel:** The kit has no command for a go. Is a `send-keys` message, or typing into the attached pane, the intended channel?
8. **Background child:** The away notes say it is untested whether a background Bash task is a direct child of the `claude` process. If it is not, the lead gets a harmless nudge every 30 minutes while it waits on B1.
9. **Notices untested:** The desktop notices, the Notification hook and the live watcher resume were not tested in the smoke.
10. **Smoke branches:** No `b2-smoke-*` branch shows on `origin` at the last fetch. Is any left to delete?
11. **Spend view:** The kit gives the operator no spend command. Is the stage report the only place to see spend against each cap?
