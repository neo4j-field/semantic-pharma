# Fix the benchmark: B2 implementation plan

**Status:** 2026-11-28T09:30:39Z. Phases 0, 1 and 2 are Complete. Phase 3 is In progress in stage O3, after the operator's kit fixes and rulings at b2 361ab55 and the kit merge `op/b2-scope` at b2 f1a5c35. The operator's B-4 go came at 07:58Z with the scope ruling file `docs/b2/inputs/scope-1128/scope-1128.md`. B-4 authoring started at 08:03Z. The Claude half finished at 09:23Z, with the validator passing. The GPT half is written but paused on BLK-10, the read check. The generator change and keying wait on it. BLK-5 to BLK-8 are closed. `x-record-azure-fixtures`, `q-check-shapes`, `l-one-sql-tool`, `r-plan-model`, `s-compare`, `q-regenerate-data`, `l-certified-sql`, `q-business-spec-2` (B-3), `q-check-facts-2`, `r-input-manifest-2`, `q-check-mix`, `s-extract`, `c-federation-check`, `l-metadata-graph`, `r-bench-run`, `s-scores`, `q-check-rerun`, `q-check-floor`, `s-leak-scan`, `l-certified-nodes`, `r-sealed-inputs`, `r-report-core`, `r-infra-start`, `s-b1-schemas` (B-6) and `s-report-columns` have merged. Two branches are open: `r-report-effort` (B-9 report part 2) in R and `l-knowledge-parity` (B-8 part 1) in L. B-8 is Blocked on BLK-11: the parity test runs 144 lines over the semantic test budget. B-8 stays open until the parity test's open gaps are fixed in the layers. B1 is done, so Phase 4 is In progress beside Phase 3. C-2 is done. C-1 is Blocked on BLK-12, because no allow rule runs the scoring commands. The plan turns revision 4 of the proposal in `docs/plans/fix-benchmarking.md` into phases. The operator attended Phase 0 and Phase 1. After the approval, the lead runs Phases 2 to 8 with no more questions.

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
- **Stalls nobody sees:** Today a stalled run is found by hand. A watcher with no model checks every log and the lead's activity, and writes what it finds to the watcher log. The lead copies each entry into `docs/b2/blocked.md`.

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
- **Approved files are pinned by hash:** The approval records a hash for each pinned setup file: the permission file, the guard hook and its tests, the agent files, `CLAUDE.md`, the fast-check script, the launch script and the watcher. The guard tests are pinned, so a builder cannot weaken them. The launch script refuses to start when any hash differs, so a file cannot change between approval and start. It checks the hashes on start only, not on resume. The live scripts are not pinned, because their real bodies merge later as reviewed product code. The hook's rule that a live script runs only from the lead's clean worktree protects them.
- **State lives in files:** The board, the audit log and `blocked.md` hold the lead's state. Compaction or a restart loses nothing that matters.
- **B-4 authoring on hold (operator ruling, 2026-11-28, recorded 2026-11-28T06:16:33Z):** The operator chose to drop the holdout split and to make other scope changes. These need a re-pin of `.claude/agents/question-author.md` and `.claude/agents/key-checker.md` first. Until the operator sends a go, the lead starts no question author or key checker run and no Codex run. Every other track keeps building and merging as normal. The operator sends the scope details and the re-pin as a kit fix. The lead changes no pinned file. **Lifted 2026-11-28T07:58:29Z:** The kit fix merged at b2 f1a5c35 with the re-pin, and the operator sent the B-4 go with the ruling file `docs/b2/inputs/scope-1128/scope-1128.md`. Its rulings R1 to R19 apply. The doc edits it names land at the next stage break.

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
  - The budgets count Python lines only, under `src/` and `tests/`. Question YAML, SQL files and docs do not count.
  - A merge fails only when its net change on the branch raises a package's source or test count while that package is over budget, or moves a package from under budget to over.
  - The lines a branch adds may hold at most about 1.2 test lines per source line. Today the scripts tests run at 2.07 and the infra tests at 1.5. The ratio applies only when the branch adds source lines, so a test-only branch passes it.
  - The scripts package has no test budget, like its source budget. Its tests were far over any budget before the kit, so a budget there would fail every branch that adds a scripts test.
  - A branch that only deletes always passes.
  - On `b2`, the gate compares each merge commit with its first parent, the `b2` before the merge, and runs before the next merge. So two branches that each pass alone cannot together push a package over budget unseen. On a failure, the lead does not push `b2` and writes a `blocked.md` entry, and the next branch for that package must cut lines to get back under. No revert or reset rule is added.
  - The full target is checked once, in Phase 8. A miss is reported, not a stop.
- **Scope fence check:** Each brief is saved under `docs/b2/briefs/` with the list of paths the branch may touch. The fence finds the brief from the branch name. Each list also covers the matching `tests/` paths and the docs the brief names. `pyproject.toml` and `uv.lock` are allowed only for dependency removals. The fast check fails a branch that changes any other path. Only the lead can widen a list, and each change gets a ruling in the audit log. The fence applies to work branches only. The lead's own commits on `b2` may touch `docs/`, plus `eval/questions` for the C-5 import.
- **Gate in CI:** The gate is the local fast check plus a green CI run on the pushed tip. CI runs every check and the whole suite on each push of `b2` or a `wp/<name>` branch, in a checks job and 5 test shards. `scripts/b2/ci_wait.py` finds the run for the exact commit, waits for it and prints green, or the failed jobs and the end of their logs. Agents run it in the background, so a session spends no turns on tests it does not run. Each stage end and the final tip before the tag need a green CI run on that `b2` tip.
- **Test scope in the fast check:** Since 2026-11-28 the local fast check runs no pytest. The CI test shards run the full suite on every pushed tip. Locally it runs ruff, the format check, strict mypy on the kit folders and the import checks on the whole tree, plus the line budgets and the scope fence. Full mypy runs only in the stage mypy CI job. On a branch the diff base is the merge base with `b2`. On `b2` the budgets diff from `HEAD^1`. `.fast-checks.txt` names the scope on its third line and the branch's added and deleted lines on its fourth.
- **Up-to-date merges:** The lead merges a branch only when it holds the `b2` tip, or when `b2` moved on only by commits under `docs/`, which run no tests. The guard blocks any other merge in the lead's worktree. Otherwise the lead asks the builder to run `git merge b2`, push and wait for CI again. Builders merge `b2` only when the lead asks, and `ci_wait.py` fails a merge the lead did not ask for. The merged code is then the code CI tested, so `b2` needs no local test run after a merge. A clean `git merge b2` after a review needs no new review when `ci_wait.py --reviewed <R>` shows the tip is that merge and nothing else. The lead merges the checked SHA, not the branch name. The lead pushes `b2` after each brief commit and each merge, and pushes it once and waits for green before the first builder starts. Every `b2` run runs to the end, because a newer `b2` push never cancels it. A red run on a merge tip is a stop in `blocked.md`.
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
- **Heavy checks:** The fast-check script holds one of two slots, as the proposal's section 8 says. The operator kept two slots after B1 on 2026-11-28 and added no third. With no local pytest, each check holds its slot for less time.
- **Docker:** One container at a time, only after B1 ends, and only after `docker ps` shows none running.
- **Live steps:** One live step at a time, except C-1 beside C-2.

### File ownership

- **One owner per path:** Each open branch owns the paths its brief names. The board lists them. The lead does not start a branch that would touch a path another open branch owns.
- **Shared files:** The knowledge YAML, the question files and the plan file in `eval/plans/` each have one owner track: L, Q and R. Another track that needs a change there asks the lead, who adds it to the owner's next branch.
- **Lead-only files:** Only the lead writes the board, the audit log, `blocked.md` and merge commits on `b2`.
- **Operator-only files:** No session writes the setup files listed in Phase 1.

## Stages

The operator decided on 2026-11-27 that B2 runs in stages of about 5 hours. The same day the operator chose that the lead goes on from one stage to the next by itself. It stops only when no track can go on without the operator. The one approval still covers all the work inside the plan.

**Stage rules:**

- **Checkpoint:** About every 5 hours, at a point where no merge is half done, the lead writes `docs/b2/stages/stage-<name>.md` and commits it on `b2`. A name is `O` or `L` and a number, such as O2. The report lists what merged, what is in flight on branches, spend against each cap, open `blocked.md` entries and the next stage's planned work. It holds no question text, keys or SQL, because the holdout must never enter git. The lead then goes on with the next stage. Running work goes on across a checkpoint.
- **Stop only to wait:** A stop rule stops its track, and the other tracks go on. The lead stops only when every track left is Blocked on a `blocked.md` entry that needs the operator. It then writes a stage report, writes the stage name to the stop marker `runs-local/b2/stage-stop` and stops. The watcher logs "stage <name> done", sends a desktop notice and never resumes or nudges the lead while the marker exists.
- **Restart:** The operator answers the entries and runs the launch script's `next` command. It checks the marker, removes it and sends the lead the fixed kickoff text. The lead reads the board, the audit log, `blocked.md` and the last stage report first.
- **Scored sections:** A question's arm runs are never split.
- **Caps:** The stages do not change any cap. Each cap still holds per phase or section, across stages.

**Estimated stages:** The design doc draft's step estimates give these figures. They are estimates, and the lead updates this table in each stage report.

| Stage | Work | Estimate |
|---|---|---|
| O1 | Phase 2: the design doc review and merge. B-3 business spec and data dictionary start. Track X deletions start. | 4 to 5 h |
| O2 to O8 | Phase 3. B-3 finishes, then B-4 runs as the long pole: authoring, trap notes, the generator change, keying, comparison and revision runs. Tracks L, S, R and X fill each stage beside it. | B-4 alone is 16 to 30 h, so 4 to 7 stages after O1 |
| L1 | C-1 B1 re-score beside C-2 federation check. It may run inside an offline stage once B1 is done and its inputs exist. | 2 to 4 h |
| L2 | C-3 load and first deploy, with the first live key check. | 2 to 4 h |
| L3 | C-4 dev pilot, then C-5 holdout draw and seal. A ceiling or floor adds 4 to 8 h, which becomes its own stage. | 1.5 to 3 h |
| L4 | C-6 coverage check and gap fixes. | 3 to 6 h |
| L5 | C-7 final deploy and live key check, C-8 tag, C-9 P0. | 3.5 to 5.5 h |
| L6 | C-10 B2.a. | 2.5 to 5 h |
| L7 | C-11 B2.b. | 2.5 to 5 h |
| L8 | C-12 second model, then C-13 write-up and C-14 hand-off. The write-up is drafted during L6 and L7. | 4 to 6 h |

So B2 takes about 13 to 17 stages, about 5 to 9 offline and 8 live.

## Phases

### Phase 0: finish the proposal

**Status:** Complete, 2026-11-27. Every item is done, and the approval record approves the proposal with this plan.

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

**Status:** Complete, 2026-11-27T22:03:08Z. Setup passed with all 29 pinned hashes matching, the watcher started and the lead started under ug.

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

- **`CLAUDE.md` for B2:** The rules from the proposal's section 7, the no-stall rules and the stop rules. It says that questions go to `blocked.md`, not to sem1 or a dialog. It says the approval covers every fix inside the plan. It names `codex-run.sh` as the one exception to the rule to wrap long runs in `timeout`, because the script applies its own timeout and a wrapped call does not match its allow rule.
- **Lead persona:** How the lead plans, briefs, merges, keeps the board and the audit log, and resumes from them. It names the parallel limits and the ownership rule above.
- **Agent files:** A builder, a reviewer, a question author and a key checker. Builders and the author cannot start subagents. The reviewer is read only. Each file preloads `python-focus` where it writes Python, and each copies the no-stall rules.
- **Permission file:** The `b2` branch's project settings, described below.
- **Guard hook and its tests:** A table-driven test covers every rule the hook holds.
- **Fixed live scripts:** One script per approved live action in the proposal's section 11. They may start as stubs that refuse to run. Their real bodies come in the tracks that own them, under review. They are not pinned by hash. When the lead merges a body, it records the body's sha256 in the audit log. A later change to a merged body is a `blocked.md` entry.
- **Fast-check script and CI:** The gate the lead merges on. It sits in the setup files, so no builder can weaken its own gate.
- **Launch script:** Described below.
- **Watcher:** Described below.
- **Wait script:** One fixed script waits for B1 inside `timeout 28800`. It exits 0 on the B1 done marker. It exits 1 on a B1 stop: a last console line `exit <rc>` other than `exit 0` that is new since the script started. It records the console's last line and time at start, so an old stop line does not count. After exit 1, the lead writes a `blocked.md` entry and starts the wait again, so it waits through a B1 resume.
- **Codex script:** One fixed script, `scripts/b2/codex-run.sh`, runs Codex for the GPT author and key checker. It applies `timeout 7200` to the authoring run and `timeout 3600` to every other run. It streams Codex's JSON events into an event log in the sealed area, so the 10-minute stall rule does not fire while Codex works. The events carry question text, so the watcher reads only the log's size and time. The script sets `PYTHONDONTWRITEBYTECODE=1`, because the worktree is outside Codex's write sandbox. It uses a clean `CODEX_HOME` in the sealed area, so the relate memory store is neither read nor written. "How the lead runs Codex" below gives the tested command. Section 5.3 of the proposal gives its folders.
- **DuckDB script:** One fixed script, `scripts/b2/duck.py`, runs a SQL file in DuckDB and does nothing else. The authors and key checkers use it in place of an open Python rule.
  - It attaches in-memory catalogs named `pharma_demo`, `supply_demo` and `knowledge`. It finds the parquet files and the knowledge files by globbing their folders, and loads each one into a table.
  - It prints the rows as JSON and the run time.
  - It loads the tables and knowledge files into memory, then sets `enable_external_access = false` and `lock_configuration = true` before it runs the query file. So SQL can read no other file. A test checks that a query calling `read_text` fails.
  - It takes `--log <path>` and writes the files it loaded there, so the lead can check reads against the allow list. Each author passes a path in its own sealed folder, because Codex cannot write the worktree.
  - It sets `temp_directory` to a new empty temp folder and installs no extensions.
  - It is standalone. It and `check_questions.py` import only the standard library, `duckdb`, `sqlglot`, `pydantic` and `pyyaml`, never anything from `src/`. The validator needs `pyyaml` for the question files. B1's `src/pharma_data/golden/db.py` imports `pharma_data.spec` and `pharma_semantic.shared.manifest`, which are outside the author worktree, so it is not copied. `duck.py` names its catalogs as literals. The validator carries its own copy of the question model. A test asserts that neither script imports from `src/`.
  - `<VENV_PYTHON>` is one small venv with only those four packages, not the project venv. It has no `pyarrow`, because DuckDB reads parquet itself.
  - With `--transpile databricks` or `--transpile tsql`, it also checks the `sqlglot` transpile. This catches parse errors and a few unsupported functions only, because `sqlglot` accepts almost any DuckDB SQL. The live key check is the real test.
- **Approval record:** `docs/b2/approval.md` holds the approved caps, the live action list, the stop rules, the line budgets, a hash for each pinned setup file and the pinned ug and Codex versions.

**How sessions get permissions:**

- **Mode:** The launch script starts the lead with the `dontAsk` mode. Anything a rule does not allow is denied at once and never prompts. Subagents inherit the mode and the rules.
- **Project settings only:** The user-level settings hold 46 allow rules, the `auto` mode and the RTK hook, which rewrites commands. The launch script loads only the project and local settings, so none of those apply in B2. Since 2026-11-27 the lead starts `claude` directly with the operator's own login, not through ug. Claude loads the OS-managed file `/Library/Application Support/ClaudeCode/managed-settings.json` whatever `--setting-sources` says. So setup, start and every resume pass with no such file, and refuse one that holds any allow rule, hook, `defaultMode`, `additionalDirectories`, `disableAllHooks`, `apiKeyHelper`, `env.ANTHROPIC_BASE_URL` or `env.CLAUDE_CODE_USE_GATEWAY`. Each start and resume logs `claude --version` to `runs-local/b2/launch.log`. `~/.claude/ucode-settings.json`, which ug wrote for the old launch and which holds the AI Gateway login, stays secret. The hook denies any Read or Bash path that names the file, and any command that prints the environment: bare `env`, `printenv`, `export -p`, `set` or `declare -p`, `jq` with `env` or `$ENV` in its filter and `ps` with `-E`, `e` or `eww`. The smoke test prints the effective rules and hooks and confirms that RTK is absent. It also checks that `python-focus` and `no-emdash` load and that login works. If the user skills do not load, they are copied into the `b2` repo's `.claude/skills` as pinned setup files. The B2 `CLAUDE.md` says not to use `rtk` commands, because the user `CLAUDE.md` imports `RTK.md`.
- **What the allow list guards:** The allow list guards against accidents, not intent. The live boundary is that no credentials are in reach of a Claude session, plus the fixed live scripts. Codex can read the Databricks config and token cache, because its sandbox does not block reads, so the lead gets only the Codex script.
- **Allow list:** The permission file allows only what the plan needs.
  - File reads and edits inside the B2 worktree and the builder worktree folder.
  - Read, Write and Edit in the sealed question area, so the Claude author and key checker can write their folders. The guard hook keeps each agent type to its own folder there.
  - The offline checks: pytest, ruff, the format check, mypy and the fast-check script, each also inside `timeout`.
  - The git commands the workflow uses: status, diff, log, show, rev-parse, branch, add with named paths, commit, worktree add and remove, `switch -c` or `checkout -b` in builder worktrees, merge on `b2`, and push of `b2` and work branches to `origin`.
  - Read-only `gh run list` and `gh run view`, so the lead can read CI.
  - The worktree script. Its author mode builds each author view as a plain copied folder, not a git worktree, so no git command in it can reach the layers. It copies only the allow list in proposal section 5.3, including `scripts/b2/check_questions.py`, which B-4 writes first.
  - Each fixed live script and the runner command, named one by one.
  - Web fetches from the vendor docs sites only, for checks such as whether Genie learns from query history.
  - The Agent tool, so the lead can start subagents.
  - Skill, ToolSearch, TaskStop, Monitor and TodoWrite.
  - `uv sync` in builder worktrees, and `uv lock` for dependency removals.
  - Read-only shell commands: `date -u`, `ls`, `cat`, `head`, `tail`, `find`, `grep`, `sed -n`, `sort`, `diff`, `jq`, `wc` and `mkdir`.
  - The wait script, the Codex script, the Codex read check script, the DuckDB script and the question validator, in the exact command shapes the brief gives as `<DUCK_CMD>` and `<CHECK_CMD>`.
  - In `dontAsk` every part of a pipe or an `&&` chain must match a rule. The smoke test runs the real command shapes from a sample brief, including `timeout N ... < /dev/null` and a pipe.
- **Deny list:** Deny rules hold in every mode.
  - Any edit under `.claude/`, `CLAUDE.md`, the fast-check script, CI files or the live scripts' guard code.
  - Push to `main`, force pushes, tag deletes and tag moves.
  - Reads of `.env` files and of the main checkout's run outputs, except the B1 status files the watcher names.
  - AskUserQuestion, plan mode and every MCP tool.
- **Guard hook:** A PreToolUse hook checks what a pattern rule cannot. It runs on Bash, Read, Grep, Glob, Edit, Write and NotebookEdit, so it can tell an agent's type on every file tool.
  - It keeps the kit's rules: no broad staging, no branch switch in the lead's worktree, no stash and no push other than `b2` and work branches.
  - It denies any command that names warehouse `1ad956697a680c71`, pauses Aura or deletes a resource.
  - It denies any Bash command that names `.env`, `.envrc`, `.databrickscfg`, `~/.databricks`, `~/.codex`, `~/.ucode`, the main checkout's `runs-local/`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. The Read deny rules do not cover Bash. The Codex script still reaches the Databricks and Codex files as a subprocess, because the hook sees only the lead's command line.
  - It denies Bash writes to pinned files: `sed -i` or `--in-place`, a sed script with a `w` command, `sort -o`, `find -fprint` and any redirect or `tee` target under a pinned path. The Edit deny rules do not cover Bash.
  - It fences the main checkout, where B1 runs. When the working folder or `git -C` resolves there, it denies every git command that is not a read, plus `uv sync` and `uv lock`, so nothing rewrites B1's `.venv` mid-run.
  - It denies every remote branch delete. The operator deletes `b2-smoke-*` branches from their own shell.
  - It denies every live script until the B1 done marker exists.
  - It denies a live script unless it runs from the lead's worktree, on `b2`, with no local change in the live script folder. So a builder cannot edit a live script and run it.
  - It denies reads of the sealed question folder by builders and reviewers. The folder is outside git, so no git command can reach it. Phase 1 first checks whether the hook can tell a subagent's type from its input. If it cannot, the author and the checker each get their own subfolder, and deny rules cover those folders from the builder and reviewer worktree paths only. A deny on the whole folder would block the author and the checker too. The fallback Claude key checker then gets its own worktree, and its isolation from the author's folder rests on its brief, as Codex's does. Phase 1 settles this before the author brief is written.
  - After B2.a starts, it denies a commit that changes anything outside `docs/`.
- **Credentials:** The B2 worktree has no `.env`. A live script loads credentials itself, and only after its precondition checks pass. Databricks auth goes through the Databricks SDK profile, as the project rules require.
- **Approvals in code:** The runner enforces the caps. The live scripts and the hook enforce the live action list. So nothing needs a person once the approval is recorded.

**How the lead runs Codex:** The operator starts Codex with `ug codex`. A background agent tested it headless on 2026-11-27, with ug 0.1.0+161 and codex-cli 0.172.0. All 3 test runs exited without a prompt.

- **What ug does:** `ug codex` checks Databricks auth and the AI Gateway, rewrites `~/.codex/ucode.config.toml` and `~/.ucode/state.json`, then runs `codex` with the Databricks AI Gateway as its model provider. It passes every other argument through, and the exit code is Codex's own. The gateway is on the `aws-partner-rk` workspace profile, not `azure-rk-knight`.
- **Token:** Codex gets its token from the provider command `ug auth-token`, which wraps `databricks auth token`. The token lasts 1 hour, and Codex refreshes it every 15 minutes, so a 2-hour run works while the CLI refresh token is valid. A failed refresh exits 1 after about 30 seconds. It does not hang. B2 runs for days, so the refresh token can expire mid-run.
- **Auth check:** Before each run, the script runs `ug auth-token` with its output sent to `/dev/null`, so the token is never printed. An auth or gateway failure exits with its own code. After any run that exits other than 0 or 124, the script runs the auth check again, because a token can expire during a 2-hour run. An auth or gateway failure is an infra stop. The script writes it to the watcher log, and the lead copies it to `blocked.md`. It writes no budget row, uses no attempt and never triggers the Claude fallback. Only a model-side failure counts toward the fallback.
- **One script, one rule:** The lead runs Codex only through `scripts/b2/codex-run.sh`. The allow list names that script by absolute path. No rule allows `ug` or `codex` directly. A prefix rule on them would also allow the interactive TUI, which hangs, sandbox bypass flags, extra folders, `exec resume` and `ug auth-token`, which mints a token. The guard hook denies any pipeline segment whose command word is `ug` or `codex`, after any env assignments and `timeout`. Paths and file names that hold the word, such as `codex-run.sh` or `codex-questions.md`, pass.
- **Inputs:** The script takes a task name and a brief file, which must sit in the sealed area's `briefs/` folder. An optional working folder must resolve under the sealed area's `codex/` folder.
- **Budget:** The script counts runs per task in a budget file in the sealed area. Each budgeted run gets at most 2 attempts, one try and one retry, so a retry does not use up the budget. The script refuses a third attempt on the same run. A run counts as a success only when the question validator passes on its outputs. A run that exits 0 but fails the validator is a failed attempt.
- **Command:** With `CODEX_HOME` set to the sealed area's `codex-home/` and `PYTHONDONTWRITEBYTECODE=1`, the script runs `timeout -k 60 <7200|3600> ug codex exec --json --skip-git-repo-check --sandbox workspace-write -c approval_policy="never" -c sandbox_workspace_write.network_access=false --disable hooks --disable plugins --disable memories -m gpt-6.2-sol -c model_reasoning_effort="high" -C <folder> -o <folder>/final-<task>-<stamp>.md - < <brief>`.
- **Why no prompt appears:** Codex reads stdin even when it has a prompt, so the brief comes in on stdin and nothing waits for input. Outside git, `exec` refuses to start without `--skip-git-repo-check`. The approval policy `never` removes approval prompts. Auth runs through the provider command, so no login appears.
- **Clean `CODEX_HOME`:** An empty folder works and needs no login or config. Codex writes its state, system skills and full session transcripts into it, so it sits in the sealed area, never in `/tmp`. The session transcripts stay as the audit record. `--disable plugins` stops Codex from cloning the plugin marketplace over the network. Codex still creates `memories_1.sqlite` in the clean home despite `--disable memories`. That is accepted, because the clean home holds no user memories and sits in the sealed area.
- **What the clean home drops:** It drops the user's MCP servers, hooks, `notify`, `AGENTS.md`, model and effort. So the script pins `gpt-6.2-sol` at effort `high`, the operator's choice on 2026-11-27.
- **Managed config:** `/etc/codex/managed_config.toml` applies whatever `CODEX_HOME` is. The script refuses to run if that file gains hooks, MCP servers or plugins.
- **Outputs:** stdout goes to `codex-logs/<task>-<stamp>.jsonl` in the sealed area, and stderr goes beside it. The log starts with ug banner lines, so its readers skip lines that are not JSON. An empty final message on exit 0 becomes exit 4.
- **Read check:** The `--json` stream can miss command events. One test run logged none, although the model wrote two files. So the read check covers the session transcripts in `CODEX_HOME` as well as the event log. A fixed script, `scripts/b2/codex-readcheck.sh`, runs it, so the lead never greps question text. It prints only paths, never text. It flags any read outside the allow list, any Codex read under the Claude author's folder and any Claude checker read under the Codex author's folder.
- **Versions:** The test used ug 0.1.0+161 and codex-cli 0.172.0. The script records both versions in each run's log and refuses to run on any other version. An update during B2 is a stop that waits for the operator's re-approval.
- **Shared home files:** ug rewrites `~/.codex/ucode.config.toml` and `~/.ucode/state.json`, and refreshes the Databricks token cache in `~/.databricks`. Phase 1 checks that B1's `azure-rk-knight` profile does not use that token cache. If it does, Codex runs wait for the B1 done marker. The operator does not run `ug codex` while a B2 Codex run is active, unless Phase 1 shows ug locks its files.
- **Background runs:** The lead runs the script with the Bash tool's background option, and Claude Code wakes it when the run exits. The lead sends no `timeout` wrapper, because the script applies its own.
- **Claude sandbox:** The project settings do not turn on Claude Code's sandbox. If B2 turns it on, the script goes in `sandbox.excludedCommands`. Codex's own sandbox cannot nest inside Claude's, and the script must reach the Databricks host and write `~/.ucode`, `~/.codex` and `~/.databricks`.
- **Reads:** Codex's sandbox does not block reads, so Codex can read `~/.databrickscfg` and the Databricks token cache. Its read isolation rests on its brief. The guard hook does not fire on ug, because ug never names `.databrickscfg` on the command line. This is why the lead gets only the script.

**How nothing stalls:**

- **No prompt can appear:** The mode denies instead of prompting. A Notification hook writes a line to the watcher log and sends a desktop notice if a permission prompt ever appears. That would mean a hole in the setup, and the smoke test checks the hook fires.
- **No input waits:** Every brief copies the no-stall rules: `< /dev/null`, `timeout`, `set -euo pipefail` and no editor or pager.
- **Waiting on B1:** The lead runs the wait script in the background. Claude Code wakes the lead when it exits. After a timeout the lead starts it again. The lead does not sit idle at an empty prompt.
- **No git prompts:** A push or commit can prompt outside Claude Code, for an ssh passphrase, a credential helper or gpg. The launch env sets `GIT_TERMINAL_PROMPT=0` and `GIT_SSH_COMMAND="ssh -o BatchMode=yes"`, and turns off gpg signing prompts. The smoke test makes one real commit and pushes one throwaway branch.
- **Watcher log:** The watcher and the Notification hook write to the untracked `runs-local/b2/watcher.log`. The lead copies each entry into `blocked.md`. So no bookkeeping change in the worktree trips the runner's tree check, which ignores `docs/`.
- **Waiting on subagents:** Subagents run in the background and wake the lead when they finish.
- **Watcher:** The watcher runs every 5 minutes with no model.
  - It writes the B1 done marker when B1's check prints `ALL PASS`, or notes a B1 stop.
  - It checks that the lead's process is alive. It resumes the conversation only when no Claude process for that session id exists, so two leads never share one conversation. It nudges the lead in its tmux session with the fixed nudge text only when the lead is idle. Idle means the lead's transcript and every file in its session's subagent folder have been unchanged for 30 minutes, and it has no child process. The launch script starts the lead with a fixed session id, and the watcher and resume use that id. It resumes at most 3 times an hour. Past that, it logs a stop and sends a notice. It never resumes or nudges the lead while the stage stop marker exists.
  - It checks every run and probe log in scratch. A log with no new line for 10 minutes gets a watcher log entry and a desktop notice. The lead copies the entry into `blocked.md`. The lead then checks and stops the process, as `CLAUDE.md` says.
  - It notes when the lead has done nothing for 30 minutes with no background wait open. That points to a lead stopped at a prompt.
- **Context:** The lead keeps its state in the board, the audit log and `blocked.md`. After compaction or a resume, it reads those three files first.

**The launch script:** It is adapted from the kit's `.claude/team.py`. It never prompts, and every command is safe to repeat.

- **Setup:** It checks that the B2 worktree is on `b2`, has no `.env` and matches every pinned hash in the approval record. It creates the builder worktree folder and the first lines of the audit log and the board.
- **Start:** It starts the watcher, then starts `claude` directly in a detached tmux session, with `VIRTUAL_ENV` unset. Since 2026-11-27 the lead no longer starts through ug. The lead gets its persona, the model, the effort, the `dontAsk` mode, the builder worktree folder as an extra directory and a kickoff prompt. The prompt tells it to read this plan and start Phase 2.
- **Status:** It shows whether the lead and the watcher are alive, the lead's last activity, the open `blocked.md` entries and the board summary.
- **Attach:** It opens the lead's tmux session in the operator's terminal.
- **Resume:** It resumes the lead's last conversation with the same flags and the fixed nudge. It does not check the hashes. It does check the OS-managed settings file, which can change between launches.
- **Next:** It starts the next stage. It checks the stage stop marker, removes it and resumes the lead with the fixed kickoff text for the next stage. It refuses to run if there is no marker.
- **Stop:** It stops the lead and the watcher. A running batch keeps its cap, and a later run resumes it by run id.

**Checklist:**
- [x] Create the B2 worktree on branch `b2`, cut from the B1 run commit, with no `.env`. The first commit copies in both plan docs, because they are not in that commit. After the approval the `b2` copies are the only ones that change.
- [x] Write the setup files above, with tests for the guard hook, the launch script and the watcher.
- [x] Add the line budget check and the scope fence check to the fast-check script, and write the per-package budgets into the approval record.
- [x] Check which memory and `CLAUDE.md` files load in the B2 worktree, including the user-level `CLAUDE.md` and `RTK.md`. The old memory must not load there. This is a known gap with a backstop. See Notes.
- [x] Choose how the author, checker and builder worktrees leave out their excluded paths. Check whether Claude Code's worktree isolation can do it. If it cannot, the worktree script makes them.
- [x] Run the smoke test. It starts a throwaway session with the B2 rules and the `dontAsk` mode, then tries every allowed command form and every denied action. Each allowed form runs, each denied action is denied, and no prompt appears.
- [x] In the smoke test, check that a subagent inherits the mode and the rules, and that the Notification hook fires on a forced prompt. The mode and rules are checked. The hook is a known gap with a backstop. See Notes.
- [x] In the smoke test, run the Codex script once through the authoring path and once through the keying path on a toy fixture. Confirm that a background run and the stdin redirect match the script's allow rule under `dontAsk`, that a direct `ug` or `codex` command is denied, and that the event log and session transcripts land in the sealed area. Check that it runs `duck.py`, writes the event log in the sealed area and uses the clean config. Run the exact `<DUCK_CMD>` and `<CHECK_CMD>` shapes under the Codex sandbox, and the Claude agent files' shapes under `dontAsk`.
- [x] In the smoke test, check that the small four-package venv runs `duck.py` and `check_questions.py` from an author view, and record its path.
- [x] In the smoke test, run one Codex exec with a short timeout, then check with `ps` that no `codex` process is left. If one is, the script runs ug in its own process group and kills the group on timeout. The smoke found a Codex tool child left in its own process group, which a group kill misses. So after every run the script also finds any process whose working folder is under the sealed area's `codex/` folder, kills it and logs the kill. Only one Codex run happens at a time. A test reruns the short-timeout case and asserts nothing is left.
- [x] Check that B1's `azure-rk-knight` profile does not use the token cache ug refreshes, and whether ug locks its home files. Both share it, and ug does not lock. See Notes for the hold.
- [x] In the smoke test, print the effective rules and hooks with project settings only, run the real command shapes from a sample brief, make one commit and push one throwaway branch.
- [x] Run the offline checks on the kit.
- [x] Have a fresh reviewer subagent review the kit.
- [x] Write the approval record with the file hashes.
- [x] The operator reads the setup files and approves once. The lead ticks this at kickoff, because the launch refuses without the approval. Ticked 2026-11-27T22:03:08Z.
- [x] Run the launch script's setup and start. The lead ticks this at kickoff. Ticked 2026-11-27T22:03:08Z.

**Completion criteria:**
- The smoke test passes with no prompt.
- The approval record names every setup file with its hash, and the operator has approved it.
- The lead is running in tmux, and the watcher is running.

**Validation:** The smoke test log, the reviewer's APPROVED on the kit's SHA and the launch script's status output.

**Status:** Complete, 2026-11-27T22:03:08Z. Validation: setup's 29 hash checks passed, the watcher log shows it started and wrote the B1 done marker, and the lead is running. Before the launch: the fresh review and olliz's re-checks are done. The ucode-settings key list and launch check (retired on 2026-11-27, see Settings sync), C-12 and the exact author rules are in. On 2026-11-27 the operator chose to approve the record once olliz OKs the new tip, and to push `b2`. The operator runs the launch.

**Notes:**
- **Author views:** They are plain copied folders, not git worktrees.
- **Memory:** The smoke loaded the B2 memory folder, `semantic-pharma-b2-memory/`. Which `CLAUDE.md` files load is not yet recorded.
- **Subagents:** A subagent inherits the allow rules, and the hook sees its `agent_id` and `agent_type`. The Notification hook is untested, because no prompt can appear in `dontAsk` mode.
- **Leftover process:** The short-timeout run left a Codex tool child in its own process group. The script now also kills any process whose working folder is under the sealed `codex/` folder.
- **Token cache:** The token cache and lock check is blocked. ug writes its two home files without a lock.
- **Push:** On 2026-11-27, with the operator's go, the throwaway branch `b2-smoke-push` was pushed under the launch git env with no prompt. It points at `c7a0e7b`, which was already on origin. The operator deleted it from their own shell on 2026-11-27.
- **Reviews:** olliz reviewed the kit three times, and every finding is applied. A fresh reviewer then listed 18 fixes, all applied. The permission classifier first denied two parts, the key list for `~/.claude/ucode-settings.json` and the launch check of that file. On 2026-11-27 the operator approved them. Both were retired later that day, see Settings sync. olliz's last rounds closed redirect gaps after `cd`, `pushd` and inside `sh -c` or `eval` bodies, and OK'd the result. The stale B1 test line from `c7a0e7b` is fixed on `b2`. The same fix goes on main after B1.
- **Stub pgrep:** The run-script helper tests saw the live B1 phase through the real `pgrep`, so 19 failed on `b2`. They now use `tests/scripts/stubs/pgrep`, which counts only processes under pytest's temp folder. The `stub_pgrep` fixture in `tests/scripts/conftest.py` makes it reusable. The same fix goes on main after B1.
- **Settings sync:** Retired on 2026-11-27, when the lead stopped starting through ug. `setup`, `start` and every resume now pass with no OS-managed file, and refuse one that holds a hook, an allow rule, `defaultMode`, `additionalDirectories`, `disableAllHooks`, `apiKeyHelper` or the two gateway env keys.
- **Known gap, memory and `CLAUDE.md`:** The smoke loaded the B2 memory folder, not the old one. The user-level `CLAUDE.md` loads, and the operator declines its `RTK.md` import at the first launch, so B2 runs without RTK. Its rules fit B2: an approved plan counts as the request, and questions go where the plan says, which is `blocked.md`.
- **Known gap, Notification hook:** No prompt can appear under `dontAsk`, so the hook could not be fired in the smoke. The watcher's idle and stall checks are the backstop.
- **Known gap, token cache:** B1's `azure-rk-knight` profile and ug's `aws-partner-rk` profile both use the shared Databricks CLI token cache, and ug writes it without a lock. So every ug call during B1 has a small chance of breaking B1's login. The operator chose to launch during B1 and accepted that risk for `start`, `resume` and the watcher's resumes. Since 2026-11-27 the lead starts without ug, so only Codex runs still call ug. To keep the other ug calls out of B1, no Codex run starts until `wait_b1.py` has exited 0, which means the B1 done marker exists. Phase 3 Track Q says so too.
- **Second opinion:** On 2026-11-27 the operator struck it from the approval. The guard blocks `ug codex`, so `ask-codex` cannot run, and the GPT cross-keying already gives a second model's check.
- **Audit log entries for the lead:** `setup` creates `docs/b2/audit-log.md`. Right after kickoff, copy these two entries into it as its first entries, dated 2026-11-27:
  - The Claude agent files differ from brief Part 2 by one line, the brief-only No stalls line. Each agent file's header holds its own no-stall rules, so the difference is harmless.
  - The leftover kill finds processes by working folder under the sealed `codex/` folder. A child that moves out of that folder escapes the kill. The stall check and `ps` are the backstop.
- **Builder and reviewer worktrees, after BLK-1:** Updated 2026-11-27T23:40:50Z. Claude Code denies `cd <worktree> && git ...` from a subagent, and a subagent's `cd` does not carry over. So, as of the operator's fix in `bc289f9`, the `builder` and `reviewer` agent files set `isolation: worktree`. The WorktreeCreate hook `.claude/hooks/make_worktree.py` makes each subagent's own worktree at `~/projects/neo4j-field/semantic-pharma-b2-wp/agent-<id>`, detached at the `b2` tip, and every call of that subagent starts there.
  - A builder runs `git switch -c wp/<name>` first. A reviewer runs `git switch --detach <sha>`.
  - `scripts/b2/worktree.py` has only its author mode. The lead makes no builder worktree. It checks that `wp/<name>` does not exist, then removes the builder's and each reviewer's worktree after the merge.
  - Where this plan says builder worktrees are made by the worktree script or named `wp/<name>` folders, read the hook-made `agent-<id>` folders instead.

### Phase 2: design doc

**Status:** Complete, 2026-11-28T00:17:35Z. Validation: the round 2 reviewer's APPROVED on `ece51bd`, a CLEAN fast check on that tip, green CI run 46086144421 on the branch and green CI run 46086787953 on the `b2` merge tip `8edaa48`. The pre-registered hash is in the audit log. Started 2026-11-27T22:03:08Z, Blocked from 22:10:39Z to 23:40:50Z on BLK-1.

**Goal:** `docs/b2/design.md` fixes every rule the later steps depend on.

**Assumptions:**
- B1 may still be running. All work is offline.

**Risks:**
- **A rule left vague:** A vague pilot rule or failed-run rule invites a judgment call later. The reviewer rejects any rule that does not name a fixed action.

**Checklist:**
- [x] A builder writes the design doc with every item in the proposal's step B-2. It starts from `docs/plans/b2-design-draft.md`, which the lead copies to `docs/b2/design.md`. The builder fills or proposes each open slot the draft lists, and applies the resolved contradictions in its section 15. The reviewer accepts or replaces each proposed value.
- [x] A fresh reviewer reviews it.
- [x] The lead merges it and records its hash in the audit log. That hash is the pre-registered one. Each later fill of a named slot is logged with the new hash and is not a deviation.
- [x] In parallel, X Cleanup branches start on pure deletions.

**Completion criteria:**
- The design doc is on `b2`, reviewed, with its hash in the audit log.

**Validation:** The reviewer's APPROVED on the exact SHA, a green fast check and a green CI run.

**Notes:**
- **Design doc hash:** The pre-registered hash is the git blob id `627745e6b32eaf87ea72084225bd1d9e7d7ecf93` of `docs/b2/design.md` at `8edaa48`. The allow list does not cover `shasum` on docs, so later slot fills are logged with their new blob id.
- **Rulings that sit beside the doc:** The audit log at 2026-11-27T23:56:37Z holds two rulings later phases need: a Codex revision run that fails twice starts the whole-half fallback (proposal 5.3), and C-3 after a ceiling reruns as design 7.1 sets out.
- **X Cleanup:** `eval_sqlglot_guard.py` merged in this phase. `record_azure_fixtures.py` goes on as a Track X branch in Phase 3.

### Phase 3: offline build

**Status:** In progress, 2026-11-28T00:17:35Z.

**Goal:** Tracks Q, L, S, R and X are done. Everything that does not need a live call is built, reviewed and merged on `b2`.

**Assumptions:**
- B1 may end at any point in this phase. Phase 4 then starts beside it.

**Risks:**
- **Question authoring runs long:** The lead keeps the other tracks moving and reports the expected finish on the board.
- **Overlap between tracks:** The ownership rule stops two branches from touching one file.
- **Leaks to the author:** The author's worktree leaves out the layer code and the B1 questions, and the guard hook blocks git reads of them.

**Checklist:**
- [ ] Track Q: B-3 business spec, then B-4 questions and keys. A Claude author and GPT through Codex each write half, and each keys the other's half, from separate author views. No Codex run starts until `wait_b1.py` has exited 0, which means the B1 done marker exists, because ug shares B1's token cache. The Claude author may start before that. Before the first authoring run, the lead records the commit and data hash both authors start from. The order is: author, trap notes, one generator change, then keying, so both keys run on planted data. After the generator change, the lead reruns the author queries on the planted data in the sealed area and marks each confirmed `needs_trap` key final. Before the first keying run, the lead records the data hash again, and the freshness test pins that one. The lead dedupes clashes. They alternate between the authors, and the design doc's seed picks who replaces the first one. Both keys and both route keys match for every question.
- [ ] Track L: B-5 layer changes, then B-8 knowledge parity. An item one platform cannot express goes in `semantic/shared/parity/not_expressible.yaml`, with its item id, the platform and a one-line reason.
- [x] Track S: B-6 B1 answer schemas and B-7 scorer, with the scorer test suite.
- [ ] Track R: B-9 runner with the report code run on simulated scores, then the run-script rows of B-10.
- [ ] Track X: the other B-10 rows, one small branch each.
- [ ] The lines-of-code report runs on every merge.

**Completion criteria:**
- Every B step in the proposal's section 9 has merged with a reviewer's APPROVED and a green check.
- The offline checks pass on the `b2` tip.

**Validation:** The green CI run for the `b2` tip, and the board showing every B step merged.

**Notes:**
- 2026-11-28T00:36:03Z Track X: `record_azure_fixtures.py` merged (b2 5862c9f). Its `.pre-commit-config.yaml` lines wait on the operator (BLK-2). More B-10 rows follow.
- 2026-11-28T00:36:03Z Track L: B-5 runs as several branches, starting with `l-one-sql-tool`. Track S: `s-compare` started. Track Q: B-3, the data regeneration body and validator part 1 are building.
- 2026-11-28T01:21:39Z Track Q: validator part 1 (`q-check-shapes`) merged (b2 dce811b). Parts 2 to 4 follow on the same file. Track S: `s-compare` is in fix round 1. Track L: `l-one-sql-tool` is in review.
- 2026-11-28T01:37:56Z Track L: `l-one-sql-tool` merged (b2 aabde3b): one SQL tool over both catalogs, the fence and the direct Fabric tool removed, and the same frozen comments on every arm. `l-certified-sql` started. Track R: `r-plan-model` started. Track Q: the business spec leak test rule was narrowed (audit log, 01:37:56Z).
- 2026-11-28T02:17:15Z Track R: B-9 part 1 `r-plan-model` merged (b2 3641423): the plan model, the seeded run order, resume, and the cap and infra stops; the old schedule command is gone. B-9 stays open for the input manifest and the `pharma-bench` command (BLK-3).
- 2026-11-28T02:41:59Z Track S: B-7 part 1 `s-compare` merged (b2 032b3fa): the answer schema model, the fact compare, the scores and the policy count; the replay grader is gone. The B-6 and B-7 item stays open for the extractor, the route score and the B1 answer schemas.
- 2026-11-28T03:34:18Z Track Q: the data regeneration body `q-regenerate-data` merged (b2 c8e530f); its hash is in the audit log. The live data run follows a green b2. B-3 is in its last fix round.
- 2026-11-28T04:00:27Z Track L: B-5 part 2 `l-certified-sql` merged (b2 a8bf6de): the certified queries are hand-written `.sql` files that arm D wraps, and the Python bodies are gone. B-5 stays open for the metadata-only graph. Track Q: the live data run is done, with the manifest hash unchanged. Stage O2 ended at the operator's request; three branches are left open for the next stage (`docs/b2/stages/stage-O2.md`).
- 2026-11-28T05:35:07Z Track Q: B-3 is done. `q-business-spec-2` merged (b2 3b47ff2): the business spec and the data dictionary, generated from the knowledge YAML and the seed-42 manifest, with freshness, coverage and leak tests. The Track Q item stays open for B-4. Validator part 2 and the input manifest are in their nit passes.
- 2026-11-28T05:41:42Z Track Q: validator part 2 `q-check-facts-2` merged (b2 cd8d6be): the key source, SQL file, tolerance and fact rules. Parts 3 and 4 (`q-check-mix`, `q-check-rerun`) follow. Track S: `s-extract` started.
- 2026-11-28T05:45:37Z Track R: B-9 part 2 `r-input-manifest-2` merged (b2 642ebc3): the input manifest and the run checks that read it. B-9 stays open for the `pharma-bench` command. Track Q: validator part 3 `q-check-mix` started.
- 2026-11-28T05:53:23Z Track R: `r-bench-run` (the `pharma-bench` command) started. Track L: B-5 part 3 `l-metadata-graph` started, with the O-5 arm N tool ruling in the audit log. Phase 4 started beside this phase with `c-federation-check`.
- 2026-11-28T06:11:00Z Track Q: validator part 3 `q-check-mix` merged (b2 8c3d734): the mix rules. Part 4 (`q-check-rerun`) follows.
- 2026-11-28T06:24:01Z Track S: B-7 part 2 `s-extract` merged (b2 ae3628e): the fact extractor with its scrubber and one retry. The LLM grader and its prompt and schema are gone. The B-6 and B-7 item stays open for the route score and the B1 answer schemas (`s-scores`).
- 2026-11-28T06:45:17Z Track L: B-5 part 3 `l-metadata-graph` merged (b2 cce3962): the Neo4j graph holds metadata only, and the supply nodes, their load files and the supply tools are gone. B-5 stays open for the certified query nodes (`l-certified-nodes`).
- 2026-11-28T06:55:38Z Track R: B-9 part 3 `r-bench-run` merged (b2 9fc5983): `pharma-bench run --plan` and `pharma-bench manifest --plan`, and the old `pharma-eval run` is gone. B-9 stays open for the report code on simulated scores, with the infra stop at phase start and the G6 check brought back. Track L: B-5 part 4 `l-certified-nodes` started.
- 2026-11-28T07:33:35Z Track S: B-7 part 3 `s-scores` merged (b2 458f012). It adds the route score, the `extract` command and the new scores file. The SQL fact path and its tests are gone. The B-7 scorer is done. The B-6 and B-7 item stays open for the B1 answer schemas (`s-b1-schemas`). At 07:27:56Z the operator approved the kit fix `op/b2-scope` and held new starts until its merge checkpoint.
- 2026-11-28T08:03:05Z Track Q: B-4 authoring started, run 1. Both authors start from b2 af6e9ce, with data manifest hash `f9650b5a…98f1`. The Claude author and the Codex authoring run started in the same turn. `q-check-rerun` is in its return check before review. `l-certified-nodes` has merged b2 and fixed the business spec, and its return check is running.
- 2026-11-28T08:08:21Z Track Q: validator part 4 `q-check-rerun` merged (b2 2b70c20): the `--rerun` mode for the trap rerun. The validator stays open for part 5, `q-check-floor` (scope ruling R1, the arm W floor). Tracks S and R: `s-leak-scan` (R12) and `r-sealed-inputs` (R10, R11) started.
- 2026-11-28T08:18:27Z Track Q: validator part 5 `q-check-floor` merged (b2 33d3951), adding the arm W floor (R1). The validator branches are done. Codex authoring run 1 exited 0 with the validator passing, but the read check flagged 2 files. The GPT half is paused on BLK-10. Track R: `r-report-core` started at 08:11Z.
- 2026-11-28T08:37:54Z Track R: `r-sealed-inputs` merged (b2 48c1ef9). A plan may now have an empty `questions` list when `holdout_questions` is set, and a runner test proves that a run reads only the named files (R10, R11). B-9 stays open for the report code.
- 2026-11-28T09:23:39Z Track Q: the Claude half of B-4 is authored. It has 24 questions with final keys and 19 trap notes, and the validator passes. The generator change and keying wait on the GPT half, which is paused on BLK-10.
- 2026-11-28T09:30:39Z Track S: `s-report-columns` merged (b2 ed7486c). It adds the `first_sql_ok`, `sql_origins`, `gov04_deprecated` and `gov04_sandbox` scores columns. After two fix rounds it merged with one finding open: `first_sql_ok` counts `uc_describe` statements as data statements. `r-report-effort` fixes that and adds the R4 to R7 report tables.
- 2026-11-28T09:10:52Z Track S: B-6 `s-b1-schemas` merged (b2 a5258d4). It adds the typed B1 answer schemas in `eval/b1_schemas/` for the C-1 re-score. That ends the B-6 and B-7 item. `s-report-columns` adds the R5 and R6 scores columns for the B-9 report.
- 2026-11-28T09:04:23Z Track L: B-8 is Blocked on BLK-11 in `docs/b2/blocked.md`. Part 1 `l-knowledge-parity` passes its tests but adds 144 semantic test lines, with no fully covered test left to delete. It parks unpushed until the operator rules.
- 2026-11-28T08:55:51Z Track R: `r-infra-start` merged (b2 980ada3). `pharma-bench run` now stops at phase start when earlier records already reach the infra limit. B-9 stays open for report parts 2 and 3. Track L: the B-8 parity test found 113 items that reach one layer arm or neither. Each is a layer fix, so B-8 gains fix branches after part 1.
- 2026-11-28T08:43:40Z Track R: B-9 part 4 `r-report-core` merged (b2 dc9ffa4). It adds report tables 1 to 3 on simulated scores, with R3, R13 and the proof that `scores` reads only `--schemas` (R11). B-9 stays open for the infra stop at phase start (`r-infra-start`, started) and the other report tables. Track L: B-8 started with part 1 `l-knowledge-parity`.
- 2026-11-28T08:31:08Z Track L: B-5 part 4 `l-certified-nodes` merged (b2 85d0cc7). It adds the certified query nodes, the `get_context` output and the knowledge text without the dropped tools. That ends B-5. Next in L is B-8 knowledge parity, so the Track L item stays open. It changed business spec lines 169, 232 and 308, so the author view is rebuilt once the Claude author run ends.
- 2026-11-28T08:23:58Z Track S: `s-leak-scan` merged (b2 9ccf020). It adds `scripts/b2/leak_scan.py`, the G5 leak scan of scope ruling R12. Running it at the tag waits on its allow rule, BLK-9. `s-b1-schemas` (B-6) started. The B-6 and B-7 item stays open for it.

### Phase 4: live preparation

**Status:** In progress, 2026-11-28T05:53:23Z, beside Phase 3 as its Assumptions allow, because B1 is done.

**Goal:** B1 is re-scored, federation is measured, and the new data and both layers are live for the first time.

**Assumptions:**
- B1 is done. The watcher has written the done marker.
- The approval covers every live action used here.

**Risks:**
- **Federation fails a feature:** The exposure table marks it missing for arm D. No arm gets a copy of Fabric data.
- **A live step fails twice:** The stop rule fires and the track goes to `blocked.md`.

**Checklist:**
- [ ] C-1 B1 re-score, beside C-2.
- [x] C-2 federation check. The design doc gets the time budget.
- [ ] C-3 load and first deploy, after B-4, B-5 and C-2.

**Completion criteria:**
- The re-score agreement table and the federation results are committed under `docs/b2/`.
- The live key check passes on the first deploy for every question within the federation time budget. Each slow question is listed and sent back to its author, and it gets the live key check again at C-7.

**Validation:** The live scripts' logs and the live key check output.

**Notes:**
- 2026-11-28T06:33:53Z C-2: the script body `c-federation-check` merged at b2 00d28f3. The first live run was refused before any live call, because two settings are missing. C-2 is Blocked on BLK-7. C-1 waits for the B1 answer schemas and the new scores (Track S).
- 2026-11-28T07:58:29Z C-2: BLK-7 is closed by the operator's settings fix in the kit merge, so the lead runs the federation check once more.
- 2026-11-28T08:00:31Z C-2: the rerun stopped in its read-only checks, because the Genie space was not found. No live work ran. C-2 is Blocked on BLK-8.
- 2026-11-28T08:18:27Z C-2 is done. The operator closed BLK-8 with the profile fix. The federation check reran once on b2 85eacce, from 08:12:45Z to 08:16:10Z, and exited 0. The results are in `docs/b2/federation-c2.md`. The design doc fills O-3 with a 30-second budget per reference query. It fills O-4 with every feature working through federation, and O-29 with Genie spend not visible. C-1 still waits for the B1 answer schemas (Track S).
- 2026-11-28T09:10:52Z C-1: the B1 answer schemas merged at b2 a5258d4, so its offline inputs exist. C-1 is Blocked on BLK-12. The allow list has no rule for the `pharma-score` commands that run the re-score.

### Phase 5: pilot and seal

**Status:** Pending.

**Goal:** The dev pilot has run and its rules have been applied, the holdout is drawn and sealed, and the layers cover the eval questions.

**Assumptions:**
- Only dev questions run in this phase.

**Risks:**
- **A ceiling:** B-4 reopens once, C-3 runs again and the pilot runs once more from the reserve. A second ceiling goes to `blocked.md`.
- **A floor:** The lead first runs the tool parity tests and the live key check. If one fails, the fix lands and the pilot runs again from the reserve. If both pass, each author lowers the share of hard and multi-hop questions in its own half once, the other model rekeys and the pilot runs once more from the reserve. A second floor goes to `blocked.md`.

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
