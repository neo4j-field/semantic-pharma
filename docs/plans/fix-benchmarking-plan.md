# Fix the benchmark: B2 implementation plan

**Status:** This is the first draft, written on 2026-11-26. It is not yet approved. It turns revision 4 of the proposal in `docs/plans/fix-benchmarking.md` into phases. The operator attends Phase 0 and Phase 1. After that, one approval starts the sessions, and they run Phases 2 to 8 with no more questions.

## Proposal

### In plain words

The proposal says what B2 must be. This plan says in what order the work happens, which parts run at the same time, and how the agent sessions run for days without a person answering prompts.

Phase 1 builds a small launch kit in a new B2 worktree. The kit holds a script that starts one long-lived lead session and one watcher, plus the permission rules, a guard hook and the agent files. The operator reads the exact text of those files and approves them once. The script then starts the lead. The lead starts builders, reviewers, the question author and the key checker as subagents, and works through the rest of the plan by itself.

No session can get stuck on a permission prompt, because every session runs in a mode that never prompts. An action on the allow list runs. Any other action is denied at once, and the agent sees the denial and either takes another route or writes a blocked entry. Dangerous actions are denied by rules and a hook in code, not by asking a person.

### Removed

- **Per-action approvals:** Each deploy, paid run and push no longer needs its own typed approval.
- **Dialogs after the approval:** No session opens an AskUserQuestion dialog after Phase 1.
- **The many-role setup:** sem1 to sem4, fab1, fab2, rez, doq and olliz are not part of B2.
- **The B1-era project settings on the `b2` branch:** The 56 allow rules that name old worktrees are replaced by the B2 rules.

### Fixed

- **Prompts that stall a session:** Today a session in default mode waits forever on a prompt nobody sees. B2 sessions run in `dontAsk` mode, so a prompt can never appear.
- **Rules held in memory and prose:** Today the limits live in memory entries and dialogs. B2 holds them in a settings file, a tested guard hook and caps in the runner.
- **Stalls nobody sees:** Today a stalled run is found by hand. A watcher with no model checks every log and the lead's activity, and writes what it finds to `docs/b2/blocked.md`.

### Added

- **Launch script:** One script starts, resumes, inspects and stops the lead and the watcher.
- **B2 permission file:** One file in the `b2` branch holds the allow, deny and hook rules for every B2 session.
- **Guard hook:** A tested hook blocks the actions that must never happen, and holds back live actions until B1 is done.
- **Fixed live scripts:** Each approved live action is one script, and the allow list names each script exactly.
- **Watcher:** A plain script checks for stalls, resumes the lead when it exits, and sends the operator a notice.
- **Board:** `docs/b2/board.md` lists every open track and branch with its owner and status, so the lead can pick up after compaction or a restart.

### Deliberately not doing

- **No `bypassPermissions`:** The docs say it is for containers and VMs. It would also skip the protection on `.git` and `.claude`, which keeps agents out of their own setup files.
- **No auto mode for long sessions:** Its classifier blocks deploys and grants by default. After 3 blocks in a row, or 20 in total, an interactive session falls back to prompting, which is a stall. The `dontAsk` mode never prompts, and its result is the same every time.
- **No second long-lived Claude session:** A separate live or QA session would bring back the hand-offs that slowed B1. The lead runs the live scripts itself in Phase C. The watcher needs no model.
- **No agent-edited permissions:** No agent can change the permission file, the hook, the agent files or `CLAUDE.md`. A change goes to `blocked.md`, and the operator makes it.
- **No cost cap on the agent sessions:** The $236 caps cover benchmark runs and extractions. The development sessions are outside them, as in B1. The budget flag works only in print mode, and the lead runs as an interactive session.

### Decisions

- **One lead and one watcher:** The lead is the only long-lived Claude session. The watcher is a plain script. The proposal's section 7.1 already chose one lead, and the review of B1 showed that more roles meant more hand-offs.
- **`dontAsk` for every session:** It denies whatever the rules do not allow, and never prompts. Subagents inherit it. It still denies AskUserQuestion and writes to `.git` and `.claude` paths, which is what B2 wants. Auto mode was dropped because of its prompt fallback, and `bypassPermissions` because it removes the protected paths.
- **Rules in the `b2` branch's project settings:** The B2 rules replace the old file on the `b2` branch only. The main checkout keeps its own file, so B1 sees no change. The launch script also passes the mode on the command line, because project settings may not set every mode.
- **Live actions through fixed scripts:** An allow rule that names one script is easy to read and to review. A broad rule such as "any databricks command" is not. Each script checks its own preconditions, such as the B1 done signal, before it does anything.
- **Lead in a detached tmux session:** The kit ran its lead in the foreground because background sessions may not edit the shared checkout. A detached tmux session keeps that foreground behavior without tying up the operator's terminal. The operator can attach at any time.
- **Approved files are pinned by hash:** The approval records a hash for each pinned setup file: the permission file, the guard hook, the agent files, `CLAUDE.md`, the fast-check script, the launch script and the watcher. The launch script refuses to start when any hash differs, so a file cannot change between approval and start. It checks the hashes on start only, not on resume. The live scripts are not pinned, because their real bodies merge later as reviewed product code. The hook's rule that a live script runs only from the lead's clean worktree protects them.
- **State lives in files:** The board, the audit log and `blocked.md` hold the lead's state. Compaction or a restart loses nothing that matters.

### Where to look

- **Benchmark design:** `docs/plans/fix-benchmarking.md`, sections 5 to 9 and 11.
- **Workflow kit:** `tmp/agent-workflow-kit/recommended-workflow.md`, with `.claude/team.py`, `.claude/hooks/guard_bash.py`, `.claude/settings.example.json` and the agent and persona files beside it.
- **Permission modes:** The Claude Code docs pages on permission modes, hooks and auto mode configuration. Phase 1 checks every claim in this plan against them with a live smoke test.
- **No-stall rules:** The project `CLAUDE.md`, section "No stalls".
- **B1 state:** The B1 runbook and the B1 freeze file in `docs/`.

### Done when

- [ ] The operator has approved the plan, the proposal and the exact setup file text once.
- [ ] The launch script started the lead and the watcher, and no session showed a permission prompt from then to the end.
- [ ] Every phase below is Complete, or Blocked with an entry in `docs/b2/blocked.md`.
- [ ] One SHA on `b2` is ready for the operator to merge and push to `main`.

## Key requirements

Every session follows these two requirements. The B2 `CLAUDE.md`, the lead persona, the builder and reviewer agent files and every brief state them.

### Keep the plan current

- **One source of truth:** This plan holds the status of every phase. The board holds the status of each branch. The audit log holds the rulings.
- **One writer:** Only the lead edits this plan.
- **Fixed update points:** The lead updates the plan at each of these points, with the time from `date -u`.
  - A phase starts. Its status becomes In progress.
  - A checklist item is done. The lead ticks it right after the merge that finished it.
  - A track stops. The phase status becomes Blocked, with a pointer to the `blocked.md` entry.
  - A phase ends. Its status becomes Complete, with the validation result.
- **Status line:** The status line at the top names the current phase and the time of the last update.
- **Notes:** Each phase's notes hold only decisions, blockers and facts a later phase needs.
- **No silent changes:** The lead may tick items, record facts and fix wording. Adding or removing work changes the scope, so it goes to `blocked.md`.
- **Phase gate:** The lead does not start the next phase until the plan shows the current one Complete or Blocked.
- **Readable alone:** The operator can tell where the work stands from this plan without reading any other file.

### Keep the implementation simple and in scope

- **Scope is the plan:** Agents build only what the proposal and this plan name. The proposal's section 6 list and section 9 steps are the whole scope.
- **Ideas wait:** An idea outside the scope goes under "Later" in the audit log. It does not go into code.
- **Simplest code that passes:** A builder writes the least code that meets the brief's acceptance rules. A maintained library or stock tool beats hand-written code, as `CLAUDE.md` already says.
- **Review checks scope:** The reviewer checks every diff against its brief for scope and simplicity, not only for bugs. Code the brief does not need is a finding.
- **Size target:** The proposal's goal 9 sets the target: about half of today's source and a third of today's tests. The lines-of-code report runs on every merge, and the board shows the totals.

The operator chose four more guards on 2026-11-27, because a prose rule alone did not stop the old suite from growing. Each guard is checked by code or by review.

- **Line budgets as a ratchet:** The approval record sets a source budget and a test budget for each package. The budgets add up to the goal 9 target. Today most packages start over budget, so a hard gate would fail almost every merge until the deletions land.
  - A merge fails only when it raises a package's source or test count while that package is over budget, or moves a package from under budget to over.
  - The lines a branch adds may hold at most about 1.2 test lines per source line. Today the scripts tests run at 2.07 and the infra tests at 1.5.
  - A branch that only deletes always passes.
  - The full target is checked once, in Phase 8. A miss is reported, not a stop.
- **Scope fence check:** Each brief is saved under `docs/b2/briefs/` with the list of paths the branch may touch. The fence finds the brief from the branch name. Each list also covers the matching `tests/` paths and the docs the brief names. `pyproject.toml` and `uv.lock` are allowed only for dependency removals. The fast check fails a branch that changes any other path. Only the lead can widen a list, and each change gets a ruling in the audit log.
- **Test rules:**
  - Each acceptance rule gets one test.
  - Edge cases of one rule go in one table-driven test.
  - A fix found in review extends an existing test. It does not add a new one.
  - One-off scripts get no tests.
  - A live service is faked with a recorded fixture, not a hand-written fake longer than about 20 lines.
- **Reviewer rejection list:** The reviewer rejects a diff that adds any of these.
  - An option, flag, setting or abstraction with no caller in the plan.
  - Defensive code for a case the plan does not name. The error handling `CLAUDE.md` requires is the exception, such as a failed read raising an error.
  - Bash beyond a thin wrapper that calls Python.
  - New process code, such as a gate, freeze file, hash check or check script the plan does not name.

## How the work runs in parallel

### Tracks

The proposal's steps fall into five offline tracks and one live track. Inside a track the steps run in order. Different tracks run at the same time.

| Track | Steps | Starts after | Needs a live call |
|---|---|---|---|
| D Design | B-2 design doc | Phase 1 | No |
| Q Questions | B-3 business spec, then B-4 questions and keys | B-2 | No |
| L Layers | B-5 layer changes, then B-8 parity | B-2 | No |
| S Scoring | B-6 B1 answer schemas and B-7 scorer, side by side | B-2 | No |
| R Runner | B-9 runner, then the run-script rows of B-10 | B-2 | No |
| X Cleanup | The other B-10 rows, one small branch each | B-2 | No |
| V Live | C-1 to C-14 | B1 done | Yes |

- **Design first:** Every other track reads the design doc, so B-2 runs alone. The lead may start X Cleanup branches that delete dead code before B-2 merges, because a deletion needs no design.
- **The long pole:** Track Q is the longest. It needs two independent keys for 48 questions. The lead starts it the moment B-3 merges and keeps the other tracks off the author and checker's files.
- **The live track:** C-1 re-score and C-2 federation check can start as soon as B1 is done and their inputs exist. They run side by side, because the re-score uses only the gateway and the federation check uses only the warehouse. Every other live step runs one at a time, because they share the warehouse, Genie and Aura.

### Dependencies

```
Phase 1 ──> B-2 ──┬──> B-3 ──> B-4 ─────────────────────┐
                  ├──> B-5 ──> B-8 ──────────────────┐  │
                  ├──> B-6 ─┐                        │  │
                  ├──> B-7 ─┴──> C-1 (after B1)      │  │
                  ├──> B-9 ──> B-10 run scripts      │  │
                  └──> B-10 other rows               │  │
B1 done ──> C-2 ─────────────────────────────────────┴──┴──> C-3 ──> C-4 ──> C-5 ──> C-6 ──> C-7 ──> C-8 ──> C-9 ──> C-10 ──> C-11 ──> C-12 ──> C-13 ──> C-14
```

C-3 also needs B-4 and B-5. C-4 also needs B-7 and B-9. C-8 also needs B-8 and B-9.

### Limits on parallel work

- **Builders at once:** At most 4 builder or author subagents run at once while B1 runs, and at most 6 after. B1 runs on the same machine.
- **Heavy checks:** The fast-check script holds one of two slots, as the proposal's section 8 says.
- **Docker:** One container at a time, only after B1 ends, and only after `docker ps` shows none running.
- **Live steps:** One live step at a time, except C-1 beside C-2.

### File ownership

- **One owner per path:** Each open branch owns the paths its brief names. The board lists them. The lead does not start a branch that would touch a path another open branch owns.
- **Shared files:** The knowledge YAML, the question files and the plan file in `eval/plans/` each have one owner track: L, Q and R. Another track that needs a change there asks the lead, who adds it to the owner's next branch.
- **Lead-only files:** Only the lead writes the board, the audit log, `blocked.md` and merge commits on `b2`.
- **Operator-only files:** No session writes the setup files listed in Phase 1.

## Phases

### Phase 0: finish the proposal

**Status:** In progress.

**Goal:** The proposal is final and agrees with this plan.

**Assumptions:**
- The operator reviews it in this session, before B1 ends or while it runs.

**Risks:**
- **Late changes:** A change to the question design after Phase 1 forces a change to the agent files, which needs the operator again.

**Checklist:**
- [x] Settle the permission mode. The operator chose `dontAsk` on 2026-11-27.
- [x] Bring the proposal up to date with the B1 facts: 180 runs in 3 blocks.
- [x] Apply olliz's review refinements that the operator accepted. The proposal is now revision 4.
- [x] Make section 7 of the proposal match this plan: one lead, one watcher, `dontAsk`, fixed live scripts and `blocked.md`.
- [x] Settle the user-level rule "discuss a bug fix with the user first". The operator removed it on 2026-11-27, and the approval covers fixes inside the plan.
- [x] Settle olliz's two remaining items. The operator cut B2 to two sections and kept the second model on 5 hard questions.

**Completion criteria:**
- The proposal and this plan agree on every role, cap, live action and stop rule.

**Validation:** A fresh reviewer subagent reads both files and lists any disagreement. The list is empty.

**Notes:** The user-level `CLAUDE.md` no longer holds the bug-discussion rule. The B2 `CLAUDE.md` says the approval covers fixes inside the plan.

### Phase 1: launch kit and the one approval

**Status:** Pending.

**Goal:** A B2 worktree holds a tested launch kit. The operator has approved its exact text. One command starts the lead, and nothing in the setup can raise a prompt.

**Assumptions:**
- This phase runs attended, in a session the operator watches. It is the last attended phase.
- It runs while B1 runs. It writes nothing in the main checkout and makes no live call.
- `tmux` is installed. It is at `/opt/homebrew/bin/tmux`.

**Risks:**
- **A rule that is too narrow:** A needed command is denied and a builder cannot finish. The agent sees the denial, so it is not a stall. The smoke test runs every command form the briefs use.
- **A rule that is too broad:** A wildcard rule matches more than intended. The guard hook checks the dangerous cases again in code, and deny rules win in every mode.
- **Behavior that differs from the docs:** The smoke test checks each claim this plan relies on before the operator approves.

**What the launch kit holds:** The phase writes these files on the `b2` branch. They are the setup files no session may change.

- **`CLAUDE.md` for B2:** The rules from the proposal's section 7, the no-stall rules and the stop rules. It says that questions go to `blocked.md`, not to sem1 or a dialog. It says the approval covers every fix inside the plan.
- **Lead persona:** How the lead plans, briefs, merges, keeps the board and the audit log, and resumes from them. It names the parallel limits and the ownership rule above.
- **Agent files:** A builder, a reviewer, a question author and a key checker. Builders and the author cannot start subagents. The reviewer is read only. Each file preloads `python-focus` where it writes Python, and each copies the no-stall rules.
- **Permission file:** The `b2` branch's project settings, described below.
- **Guard hook and its tests:** A table-driven test covers every rule the hook holds.
- **Fixed live scripts:** One script per approved live action in the proposal's section 11. They may start as stubs that refuse to run. Their real bodies come in the tracks that own them, under review. They are not pinned by hash.
- **Fast-check script and CI:** The gate the lead merges on. It sits in the setup files, so no builder can weaken its own gate.
- **Launch script:** Described below.
- **Watcher:** Described below.
- **Wait script:** One fixed script waits for B1 inside `timeout 28800`. It exits 0 on the B1 done marker and 1 on a B1 stop.
- **Codex script:** One fixed script runs Codex for the GPT author and key checker, with the relate-memory hooks off. Section 5.3 of the proposal gives its sandbox and folders.
- **Approval record:** `docs/b2/approval.md` holds the approved caps, the live action list, the stop rules, the line budgets and a hash for each pinned setup file.

**How sessions get permissions:**

- **Mode:** The launch script starts the lead with the `dontAsk` mode. Anything a rule does not allow is denied at once and never prompts. Subagents inherit the mode and the rules.
- **Project settings only:** The user-level settings hold 46 allow rules, the `auto` mode and the RTK hook, which rewrites commands. The launch script loads only the project and local settings, so none of those apply in B2. The smoke test prints the effective rules and hooks and confirms that RTK is absent.
- **Allow list:** The permission file allows only what the plan needs.
  - File reads and edits inside the B2 worktree and the builder worktree folder.
  - The offline checks: pytest, ruff, the format check, mypy and the fast-check script, each also inside `timeout`.
  - The git commands the workflow uses: status, diff, log, show, add with named paths, commit, worktree add and remove, merge on `b2`, and push of `b2` and work branches to `origin`.
  - The worktree script that makes sparse worktrees.
  - Each fixed live script and the runner command, named one by one.
  - Web fetches from the vendor docs sites only, for checks such as whether Genie learns from query history.
  - The Agent tool, so the lead can start subagents.
  - Skill, ToolSearch, TaskStop, Monitor and TodoWrite.
  - `uv sync` in builder worktrees, and `uv lock` for dependency removals.
  - `uv run python` and DuckDB for the authors.
  - Read-only shell commands: `date -u`, `ls`, `cat`, `grep`, `sed -n`, `wc` and `mkdir`.
  - The wait script and the Codex script.
  - In `dontAsk` every part of a pipe or an `&&` chain must match a rule. The smoke test runs the real command shapes from a sample brief, including `timeout N ... < /dev/null` and a pipe.
- **Deny list:** Deny rules hold in every mode.
  - Any edit under `.claude/`, `CLAUDE.md`, the fast-check script, CI files or the live scripts' guard code.
  - Push to `main`, force pushes, tag deletes and tag moves.
  - Reads of `.env` files and of the main checkout's run outputs, except the B1 status files the watcher names.
  - AskUserQuestion, plan mode and every MCP tool.
- **Guard hook:** A PreToolUse hook on Bash checks what a pattern rule cannot.
  - It keeps the kit's rules: no broad staging, no branch switch in the lead's worktree, no stash and no push other than `b2` and work branches.
  - It denies any command that names warehouse `1ad956697a680c71`, pauses Aura or deletes a resource.
  - It denies every live script until the B1 done marker exists.
  - It denies a live script unless it runs from the lead's worktree, on `b2`, with no local change in the live script folder. So a builder cannot edit a live script and run it.
  - It denies reads of the sealed question folder by builders and reviewers. The folder is outside git, so no git command can reach it. Phase 1 first checks whether the hook can tell a subagent's type from its input. If it cannot, the author and the checker each get their own subfolder, and deny rules cover those folders from the builder and reviewer worktree paths only. A deny on the whole folder would block the author and the checker too. Phase 1 settles this before the author brief is written.
  - After B2.a starts, it denies a commit that changes anything outside `docs/`.
- **Credentials:** The B2 worktree has no `.env`. A live script loads credentials itself, and only after its precondition checks pass. Databricks auth goes through the Databricks SDK profile, as the project rules require.
- **Approvals in code:** The runner enforces the caps. The live scripts and the hook enforce the live action list. So nothing needs a person once the approval is recorded.

**How nothing stalls:**

- **No prompt can appear:** The mode denies instead of prompting. A Notification hook writes a line to the watcher log and sends a desktop notice if a permission prompt ever appears. That would mean a hole in the setup, and the smoke test checks the hook fires.
- **No input waits:** Every brief copies the no-stall rules: `< /dev/null`, `timeout`, `set -euo pipefail` and no editor or pager.
- **Waiting on B1:** The lead runs the wait script in the background. Claude Code wakes the lead when it exits. After a timeout the lead starts it again. The lead does not sit idle at an empty prompt.
- **No git prompts:** A push or commit can prompt outside Claude Code, for an ssh passphrase, a credential helper or gpg. The launch env sets `GIT_TERMINAL_PROMPT=0` and `GIT_SSH_COMMAND="ssh -o BatchMode=yes"`, and turns off gpg signing prompts. The smoke test makes one real commit and pushes one throwaway branch.
- **Watcher log:** The watcher and the Notification hook write to the untracked `runs-local/b2/watcher.log`. The lead copies each entry into `blocked.md`. So no bookkeeping change in the worktree trips the runner's tree check, which ignores `docs/`.
- **Waiting on subagents:** Subagents run in the background and wake the lead when they finish.
- **Watcher:** The watcher runs every 5 minutes with no model.
  - It writes the B1 done marker when B1's check prints `ALL PASS`, or notes a B1 stop.
  - It checks that the lead's process is alive. It resumes the conversation only when no Claude process for that session id exists, so two leads never share one conversation. It nudges an idle lead in its tmux session with the fixed nudge text. It resumes at most 3 times an hour. Past that, it logs a stop and sends a notice.
  - It checks every run and probe log in scratch. A log with no new line for 10 minutes gets a `blocked.md` entry and a desktop notice. The lead then checks and stops the process, as `CLAUDE.md` says.
  - It notes when the lead has done nothing for 30 minutes with no background wait open. That points to a lead stopped at a prompt.
- **Context:** The lead keeps its state in the board, the audit log and `blocked.md`. After compaction or a resume, it reads those three files first.

**The launch script:** It is adapted from the kit's `.claude/team.py`. It never prompts, and every command is safe to repeat.

- **Setup:** It checks that the B2 worktree is on `b2`, has no `.env` and matches every pinned hash in the approval record. It creates the builder worktree folder and the first lines of the audit log and the board.
- **Start:** It starts the watcher, then starts the lead in a detached tmux session. The lead gets its persona, the model, the effort, the `dontAsk` mode, the builder worktree folder as an extra directory and a kickoff prompt. The prompt tells it to read this plan and start Phase 2.
- **Status:** It shows whether the lead and the watcher are alive, the lead's last activity, the open `blocked.md` entries and the board summary.
- **Attach:** It opens the lead's tmux session in the operator's terminal.
- **Resume:** It resumes the lead's last conversation with the same flags and the fixed nudge. It does not check the hashes.
- **Stop:** It stops the lead and the watcher. A running batch keeps its cap, and a later run resumes it by run id.

**Checklist:**
- [ ] Create the B2 worktree on branch `b2`, cut from the B1 run commit, with no `.env`. The first commit copies in both plan docs, because they are not in that commit. After the approval the `b2` copies are the only ones that change.
- [ ] Write the setup files above, with tests for the guard hook, the launch script and the watcher.
- [ ] Add the line budget check and the scope fence check to the fast-check script, and write the per-package budgets into the approval record.
- [ ] Check which memory and `CLAUDE.md` files load in the B2 worktree, including the user-level `CLAUDE.md` and `RTK.md`. The old memory must not load there.
- [ ] Choose how the author, checker and builder worktrees leave out their excluded paths. Check whether Claude Code's worktree isolation can do it. If it cannot, the worktree script makes them.
- [ ] Run the smoke test. It starts a throwaway session with the B2 rules and the `dontAsk` mode, then tries every allowed command form and every denied action. Each allowed form runs, each denied action is denied, and no prompt appears.
- [ ] In the smoke test, check that a subagent inherits the mode and the rules, and that the Notification hook fires on a forced prompt.
- [ ] In the smoke test, print the effective rules and hooks with project settings only, run the real command shapes from a sample brief, make one commit and push one throwaway branch.
- [ ] Run the offline checks on the kit.
- [ ] Have a fresh reviewer subagent review the kit.
- [ ] Write the approval record with the file hashes.
- [ ] The operator reads the setup files and approves once.
- [ ] Run the launch script's setup and start.

**Completion criteria:**
- The smoke test passes with no prompt.
- The approval record names every setup file with its hash, and the operator has approved it.
- The lead is running in tmux, and the watcher is running.

**Validation:** The smoke test log, the reviewer's APPROVED on the kit's SHA and the launch script's status output.

**Notes:** None yet.

### Phase 2: design doc

**Status:** Pending.

**Goal:** `docs/b2/design.md` fixes every rule the later steps depend on.

**Assumptions:**
- B1 may still be running. All work is offline.

**Risks:**
- **A rule left vague:** A vague pilot rule or failed-run rule invites a judgment call later. The reviewer rejects any rule that does not name a fixed action.

**Checklist:**
- [ ] A builder writes the design doc with every item in the proposal's step B-2.
- [ ] A fresh reviewer reviews it. If the second opinion line stays in the approval, a second model reviews it too.
- [ ] The lead merges it and records its hash in the audit log.
- [ ] In parallel, X Cleanup branches start on pure deletions.

**Completion criteria:**
- The design doc is on `b2`, reviewed, with its hash in the audit log.

**Validation:** The reviewer's APPROVED on the exact SHA and a green fast check.

**Notes:** None yet.

### Phase 3: offline build

**Status:** Pending.

**Goal:** Tracks Q, L, S, R and X are done. Everything that does not need a live call is built, reviewed and merged on `b2`.

**Assumptions:**
- B1 may end at any point in this phase. Phase 4 then starts beside it.

**Risks:**
- **Question authoring runs long:** The lead keeps the other tracks moving and reports the expected finish on the board.
- **Overlap between tracks:** The ownership rule stops two branches from touching one file.
- **Leaks to the author:** The author's worktree leaves out the layer code and the B1 questions, and the guard hook blocks git reads of them.

**Checklist:**
- [ ] Track Q: B-3 business spec, then B-4 questions and keys. A Claude author and GPT through Codex each write half, and each keys the other's half, in separate sparse worktrees. The lead dedupes clashes. Both keys and both route keys match for every question.
- [ ] Track L: B-5 layer changes, then B-8 parity.
- [ ] Track S: B-6 B1 answer schemas and B-7 scorer, with the scorer test suite.
- [ ] Track R: B-9 runner with the report code run on simulated scores, then the run-script rows of B-10.
- [ ] Track X: the other B-10 rows, one small branch each.
- [ ] The lines-of-code report runs on every merge.

**Completion criteria:**
- Every B step in the proposal's section 9 has merged with a reviewer's APPROVED and a green check.
- The offline checks pass on the `b2` tip.

**Validation:** The fast check result for the `b2` tip, and the board showing every B step merged.

**Notes:** None yet.

### Phase 4: live preparation

**Status:** Pending.

**Goal:** B1 is re-scored, federation is measured, and the new data and both layers are live for the first time.

**Assumptions:**
- B1 is done. The watcher has written the done marker.
- The approval covers every live action used here.

**Risks:**
- **Federation fails a feature:** The exposure table marks it missing for arm D. No arm gets a copy of Fabric data.
- **A live step fails twice:** The stop rule fires and the track goes to `blocked.md`.

**Checklist:**
- [ ] C-1 B1 re-score, beside C-2.
- [ ] C-2 federation check. The design doc gets the time budget.
- [ ] C-3 load and first deploy, after B-4, B-5 and C-2.

**Completion criteria:**
- The re-score agreement table and the federation results are committed under `docs/b2/`.
- The live key check passes on the first deploy.

**Validation:** The live scripts' logs and the live key check output.

**Notes:** None yet.

### Phase 5: pilot and seal

**Status:** Pending.

**Goal:** The dev pilot has run and its rules have been applied, the holdout is drawn and sealed, and the layers cover the eval questions.

**Assumptions:**
- Only dev questions run in this phase.

**Risks:**
- **A ceiling:** B-4 reopens once and C-3 runs again. A second ceiling goes to `blocked.md`.
- **A floor:** The lead first runs the tool parity tests and the live key check. If one fails, the fix lands and the pilot runs again from the reserve. If both pass, the author lowers the share of hard and multi-hop questions once. A second floor goes to `blocked.md`.

**Checklist:**
- [ ] C-4 dev pilot, with the design doc's rules applied as fixed actions.
- [ ] C-5 holdout draw and seal. The 32 eval questions are committed. The 8 holdout questions stay in the git-ignored sealed folder, and the lead records its hash.
- [ ] C-6 coverage check. Gap fixes are general rules in the knowledge YAML. The holdout audit passes.

**Completion criteria:**
- The pilot result, the draw seed and the draw are in the design doc.
- The holdout audit passes on the `b2` tip.

**Validation:** The pilot report and the holdout audit output.

**Notes:** None yet.

### Phase 6: freeze and P0

**Status:** Pending.

**Goal:** The tag `b2-start` freezes the setup, and P0 passes its go rules on it.

**Assumptions:**
- Every condition in the proposal's section 5.4 holds before the tag.

**Risks:**
- **P0 finds a defect:** The fix lands, the tag moves and P0 runs again. A second P0 failure goes to `blocked.md`.

**Checklist:**
- [ ] C-7 final deploy and live key check.
- [ ] C-8 tag and manifest.
- [ ] C-9 P0, one run at a time.

**Completion criteria:**
- The tag exists, the manifest is written, and P0's go rules pass.

**Validation:** The runner's P0 report.

**Notes:** None yet.

### Phase 7: scored runs

**Status:** Pending.

**Goal:** B2.a, B2.b and the second-model runs are done, scored and reported.

**Assumptions:**
- The tag never moves in this phase. Only `docs/` may change, and the guard hook enforces it.

**Risks:**
- **A section fails its go rules twice:** The stop rule fires.
- **Long runs:** The watcher checks the run log every 5 minutes.

**Checklist:**
- [ ] C-10 B2.a, with its section report.
- [ ] C-11 B2.b, with its section report.
- [ ] C-12 second model.
- [ ] Beside the runs, the lead drafts the write-up from each section report as it lands.

**Completion criteria:**
- Every section report and the second-model report exist, and no cap was passed.

**Validation:** The runner's reports and its final log lines.

**Notes:** None yet.

### Phase 8: write-up and hand-off

**Status:** Pending.

**Goal:** The report is done and one SHA on `b2` is ready for the operator.

**Assumptions:**
- The operator merges and pushes `main`. No session does.

**Risks:**
- **Report drift:** A number typed by hand can drift from the runner's output. The report code builds every table.

**Checklist:**
- [ ] C-13 write-up with every table the design doc names, plus the disclosures.
- [ ] C-14 hand-off: the final SHA, the audit log and the list of `blocked.md` entries.
- [ ] Stop the lead and the watcher with the launch script.

**Completion criteria:**
- The report is on `b2`, reviewed, and the hand-off names one SHA.

**Validation:** The reviewer's APPROVED on the final SHA and a fresh build of the report that matches the committed one.

**Notes:** None yet.
