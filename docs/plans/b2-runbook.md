# Runbook: B2

This file is the operator's checklist for B2. B2 has one lead Claude Code session, one watcher script, and the subagents and Codex runs the lead starts. The plan is `docs/plans/fix-benchmarking-plan.md`, and `docs/b2/approval.md` on `b2` holds the caps, flags and pins. This runbook follows the kit at `b2` tip `361ab55`, which merges the `op/blk2-blk3` kit fixes made after stage O2. B1 is done, and the lead has finished stages O1 and O2.

## Names and rules

- **`KIT`:** `KIT` is the lead's worktree, `/Users/ryanknight/projects/neo4j-field/semantic-pharma-b2`, on branch `b2`. Every block below runs from there unless it says otherwise.
- **`MAIN`:** `MAIN` is the main checkout, `/Users/ryanknight/projects/neo4j-field/semantic-pharma`. B1 runs there, so no B2 command writes in it.
- **`SCRATCH`:** `SCRATCH` is `/Users/ryanknight/projects/neo4j-field/semantic-pharma-b2-scratch`. It holds the B1 done marker `b1-done`, `wait_b1.log` and the operator's `op/<name>` worktrees.
- **Operator:** From 2026-11-27 the daz session drives every stage: kit fixes between stages, `launch.py stop`, `start` and `next`, rulings through tmux, and reading the stage reports. You can run any block yourself as well.
- **`SEALED`:** `SEALED` is `/Users/ryanknight/projects/neo4j-field/semantic-pharma-b2-sealed`. It holds the question folders and the Codex logs, outside git.
- **Lead files:** `runs-local/b2/` holds `lead-session-id`, `watcher.log`, `launch.log` and the stop marker `stage-stop`. `docs/b2/` holds the board, the audit log, `blocked.md` and the stage reports in `stages/`. The lead writes them all, except `watcher.log`, which the watcher writes, and `launch.log`, which `launch.py` writes.
- **Paste blocks:** The operator, or you in your own terminal, runs each block. Each command ends with `< /dev/null`, and long ones run inside `timeout`. Exit code 124 means a timeout, so report it.
- **Shared git folder:** `KIT` shares `MAIN`'s `.git`, so every git command here passes `-c gc.auto=0`.
- **Never print:** Never print the Codex logs, the sealed folders, the lead's transcripts, `~/.claude/ucode-settings.json`, `.env` files, `~/.databrickscfg` or the environment. The one exception is `SEALED/codex-budget.tsv`, which holds only run counts, stamps and paths.

## 1. Before the launch

### 1.1 Decisions

- **C2:** Decided 2026-11-28: you do not see live script bodies before their first run. They run after review under the `approval.md` caps and the stop rules. The lead has the ruling.
- **Managed settings:** Every `start` and `resume` checks `/Library/Application Support/ClaudeCode/managed-settings.json`, reading key names only. No file passes. A file that holds `hooks`, `permissions.allow`, `permissions.defaultMode`, `permissions.additionalDirectories`, `disableAllHooks`, `apiKeyHelper`, `env.ANTHROPIC_BASE_URL` or `env.CLAUDE_CODE_USE_GATEWAY` refuses the launch. `next` checks it only when it resumes a dead lead; a live lead gets the kickoff through tmux.
- **Second opinion:** Struck on 2026-11-27. The guard blocks `ug codex`, and the GPT cross-keying already gives a second model's check.
- **Stages:** On 2026-11-27 you chose that the lead goes on from stage to stage by itself. It stops only when every track left waits on you, and the operator then drives the next stage.
- **Token cache:** B1 finished and wrote `SCRATCH/b1-done`, so the shared Databricks CLI token cache risk from launching during B1 is over.
- **Done:** C-12, the smoke cleanup, the `iso-smoke` cleanup, the `tests/scripts/test_run_scripts.py:1103` fix on main, the throwaway push, the plan copies, the design draft on `b2` and the two away-note audit entries, which now sit in the plan's Phase 1 Notes.

### 1.2 Check the approval and CI

The prep session makes the approval commit after olliz's OK and a green CI run, and pushes it. Check it:

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
git -c gc.auto=0 --no-pager fetch origin b2 < /dev/null
git -c gc.auto=0 --no-pager status --short --branch < /dev/null
git -c gc.auto=0 --no-pager show origin/b2:docs/b2/approval.md < /dev/null | grep -nx '\*\*Status:\*\* APPROVED'
grep -E '^[0-9a-f]{64}  ' docs/b2/approval.md < /dev/null | shasum -a 256 -c - | grep -vc ': OK$'
ls .env < /dev/null
/opt/homebrew/bin/timeout 3000 uv run python scripts/b2/ci_wait.py b2 "$(git -c gc.auto=0 rev-parse HEAD < /dev/null)" < /dev/null
```

- **Branch:** The status shows `## b2...origin/b2` and no changed files.
- **Approval:** The grep prints `3:**Status:** APPROVED`.
- **Pins:** The pin count prints `0`, which means all 31 pins say OK.
- **No `.env`:** `ls` says no such file.
- **CI:** `ci_wait` prints `green: run <id>, b2 at <sha>` and exits 0.

If you make the approval commit yourself, read the record first, then run this and push:

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
sed -i '' 's/^\*\*Status:\*\* NOT APPROVED$/**Status:** APPROVED/' docs/b2/approval.md < /dev/null
git -c gc.auto=0 --no-pager diff -- docs/b2/approval.md < /dev/null
git -c gc.auto=0 add docs/b2/approval.md < /dev/null
GIT_EDITOR=true git -c gc.auto=0 commit -m "Approve the B2 kit" < /dev/null
GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND="ssh -o BatchMode=yes" /opt/homebrew/bin/timeout 120 git -c gc.auto=0 --no-pager push origin b2 < /dev/null
```

Then run the check block again.

## 2. Launch

### 2.1 Setup

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
/opt/homebrew/bin/timeout 300 uv run python scripts/b2/launch.py setup < /dev/null
```

- **Success:** It prints `setup ok: on b2, no .env, 31 pinned hashes match` and exits 0. It makes the worktree folder, `runs-local/b2/`, the board and the audit log.
- **Refusal:** It prints `setup refused: <reason>` and exits 1.
- **Managed settings:** A refusal that says `the managed settings file holds <key>` means that file would change the lead's hooks, permissions or model route. Only you change that file.

### 2.2 Start

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
/opt/homebrew/bin/timeout 120 uv run python scripts/b2/launch.py start < /dev/null
/opt/homebrew/bin/timeout 120 uv run python scripts/b2/launch.py status < /dev/null
```

- **Expected:** `start` prints `watcher: started` and `lead: started in tmux session b2-lead, session id <uuid>`. `status` prints `lead: alive <uuid>` and `watcher: alive`.
- **Version:** `start` and `resume` each add a `claude --version` line to `runs-local/b2/launch.log`, since nothing pins the version.
- **Kickoff:** The first start began Phase 2. After a stage stop, use `next` (section 4), not a new start.
- **Repeat:** A second `start` never starts a second lead.

### 2.3 Answer the import dialog once

Your user `CLAUDE.md` imports `RTK.md`, so a launch may stop at "Allow external CLAUDE.md file imports?". Attach, choose not to allow it, then detach with Ctrl-b then d. Never press Ctrl-c in the lead's pane. `attach` needs a terminal, so it is the one command without `< /dev/null`.

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
uv run python scripts/b2/launch.py attach
```

## 3. While B2 runs

### 3.1 The watch block

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
/opt/homebrew/bin/timeout 120 uv run python scripts/b2/launch.py status < /dev/null
tail -n 20 runs-local/b2/watcher.log < /dev/null
tail -n 5 runs-local/b2/launch.log < /dev/null
ls docs/b2/stages < /dev/null
tail -n 30 docs/b2/audit-log.md < /dev/null
cat docs/b2/blocked.md < /dev/null
cat /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2-sealed/codex-budget.tsv < /dev/null
git -c gc.auto=0 --no-pager log --oneline -15 b2 < /dev/null
```

- **Stage reports:** The lead commits a report in `docs/b2/stages/` about every 5 hours and goes on. Each lists merges, spend against each cap and open `blocked.md` entries. It is the place to see spend.
- **`blocked.md`:** A stop rule stops one track and adds one entry. The other tracks go on, so read new entries at each check. The file may not exist early on.
- **Watcher log:** The watcher logs nudges and resumes with no desktop notice, so read it at each check.

### 3.2 Desktop notices

| Notice | Meaning | What to do |
|---|---|---|
| `B1 done: phase check ALL PASS, wrote the B1 done marker` | Codex and the live track may start. | Nothing. |
| `B1 stop` or `B1 console ends in exit 0 but phase check exit <n>` | B1 stopped or failed its check. | Follow the B1 runbook. |
| `stage <name> done` | Every track left waits on you. | Go to section 4. |
| `stop: the lead died 3 times in an hour, so no more resumes` | The watcher stopped resuming. | Go to section 5.1. |
| `stall: <path> has no new line for <n> minutes` | A held-open log has not changed in 10 minutes. | Go to section 3.3. |
| `B2 <kind>` | Claude Code raised a notification. | Read `watcher.log`. A permission prompt means a hole in the setup, so stop the lead and fix it. |

### 3.3 Stalls

The lead copies each stall line into `blocked.md` and stops the process. Give it one 5-minute watcher tick. Codex runs end on their own timeouts, so leave them. If the lead does not act, find the process:

```bash
lsof -t -- <path-from-the-notice> < /dev/null
ps -o pid,etime,stat,command -p <pid> < /dev/null
```

If it is not a Codex run, stop it with `kill <pid>` and tell the lead with section 5.3. If `status` shows `last activity` older than 1 hour and the watcher log shows no nudge, attach and look.

## 4. When the lead waits on you

The `stage <name> done` notice means the lead wrote a stage report and the stop marker and stopped, because every track left is Blocked on a `blocked.md` entry that needs you. Read them:

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
cat runs-local/b2/stage-stop < /dev/null
cat "docs/b2/stages/stage-$(cat runs-local/b2/stage-stop < /dev/null).md" < /dev/null
cat docs/b2/blocked.md < /dev/null
git -c gc.auto=0 --no-pager status --short < /dev/null
```

Send your answers first with section 5.3, because the lead takes rulings only from words in its own session. Then run `next` right away, so the lead reads the answers before it checks its tracks and no stale marker stays behind. If `status` shows the lead process is gone, run `next` first and send the answers right after it.

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
/opt/homebrew/bin/timeout 120 uv run python scripts/b2/launch.py next < /dev/null
/opt/homebrew/bin/timeout 120 uv run python scripts/b2/launch.py status < /dev/null
```

- **Expected:** `next` removes the marker and prints `lead: sent the kickoff after stage <name>` or `lead: resumed session <uuid> in tmux session b2-lead`.
- **Refusal:** With no marker it prints `next refused: no stage stop marker; the lead has not ended a stage`.
- **Entries that need you:** These include a cost past a cap or the used reserve, a live action or dependency off the list, a change outside `docs/` after B2.a starts, a second pilot ceiling or floor, a second P0 failure, a section failing its go rules twice, a live step failing twice, a review open after 2 fix rounds, a Codex auth stop and a ug or Codex version change. They also include the Track Q go stops for a question still open at the pilot revision or a slow eval question at C-7, P8 with too few dev questions, a `FLAGGED` read check and the post-pilot `blocked.md` cases.
- **Codex auth stop:** Exit 5 means the AI Gateway auth failed. Renew the auth in your own shell, then tell the lead. The run used no attempt.

### 4.1 Kit fixes between stages

When a stage report or a `blocked.md` entry needs a change to the kit, the operator makes it while the lead waits:

1. Run `launch.py stop`, so no one writes in `KIT`.
2. Build on `op/<name>` in a `SCRATCH` worktree. Write the failing test first, get olliz's quick design review, then fix, lint and run only the touched tests by node id. CI runs the full suite.
3. Re-pin the changed pinned files once, and check that the pin count in section 1.2 prints `0`.
4. Push `op/<name>` with a plain push. olliz runs a probe review while CI runs.
5. After olliz approves and CI is green, merge `op/<name>` into `b2` in `KIT` and push `b2`.
6. Run `launch.py start`, which starts the watcher and reports the lead as not running, then `next`, then send the rulings with section 5.3.

## 5. Recovery

### 5.1 The lead died

The watcher resumes a dead lead within 5 minutes, at most 3 times in an hour. After the cap, read `watcher.log`, attach to find the cause, then restart the watcher:

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
/opt/homebrew/bin/tmux kill-session -t b2-watcher < /dev/null
/opt/homebrew/bin/timeout 120 uv run python scripts/b2/launch.py start < /dev/null
```

After a reboot or tmux crash, run the same `start`. If a stop marker exists, run `next` instead.

### 5.2 Manual resume

```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
/opt/homebrew/bin/timeout 120 uv run python scripts/b2/launch.py resume < /dev/null
```

`resume` refuses while a lead process holds the session id. Use `next`, not `resume`, when a stop marker exists. A pin mismatch on `start` or `setup` means a pinned file changed: stop, and re-pin only through section 4.1.

### 5.3 Send the lead a go or a ruling

Send it only while the lead process is alive. Name the `blocked.md` entry.

```bash
/opt/homebrew/bin/tmux send-keys -t b2-lead -l "Operator: <your go or ruling, naming the blocked.md entry>" < /dev/null
/opt/homebrew/bin/tmux send-keys -t b2-lead Enter < /dev/null
```

## 6. Yours only, and never

- **Yours only:** You push any tag, and merge the final `b2` into `main` and push it. The operator pushes its own `main` commits with a plain `git push origin main`, which your rules allow in this checkout only since 2026-11-28. You approve a version change, a scope change, a new dependency, a live action off the list and spend past a cap. You renew Databricks auth and edit `~/.claude/ucode-settings.json`. You delete remote branches. A kit-fix re-pin needs only olliz's approval and green CI, after which the operator pushes `b2`.
- **Never:** Never pause Aura. Never touch warehouse `1ad956697a680c71`. Run one Docker container at a time, after B1, when `docker ps` shows none. Never tear down, delete a cloud resource or grant to a new principal. Never write `SCRATCH/b1-done` by hand. Never run `ug codex` during a B2 Codex run. Never edit the lead's records, permissions, hooks or agent files while the lead runs. Never run `uv sync` or a git write in `MAIN` while B1 runs.

## Known limits

- **Launch env:** tmux starts the lead with the tmux server's environment, so launch from a shell that exports no credentials.
- **`launch.py stop`:** It kills `b2-lead` without waiting for running Codex runs or waits, so use it only while the lead waits on you.
- **`next` failure:** `next` removes the marker before it sends the kickoff. If the send fails, the watcher may resume the lead with the nudge text, which also tells it to read its records. If `next` resumes a dead lead and the resume is refused, the marker is already gone, so a second `next` says `the lead has not ended a stage`, and the watcher spends its 3 resumes an hour on refused resumes. Fix the cause, restart the watcher as in section 5.1, then run `resume`.
- **Untested:** The desktop notices, the Notification hook, the live watcher resume and whether a background Bash task counts as the lead's child. If it does not, the lead gets a harmless nudge every 30 minutes while it waits on B1.
