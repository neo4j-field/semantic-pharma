# Future work: a reusable operator kit and the LangGraph move

**Status:** Future work, not scheduled. On 2026-11-29 the user cut B3 to benchmark improvements only, so this plan no longer runs as B3. The current B3 plan is `docs/plans/b3-plan.md`. This file keeps rev 4 as it was approved, so the LangGraph move and the full reusable kit can come back as their own batch. Its four kit parts and the post-B2 fixes moved into the current B3 plan. Each item here needs a new plan and the user's approval before any work starts.

**Original status:** Approved, rev 4, 2026-11-29. The revision log at the end holds the history.

## Summary

B2 showed that one operator session can drive one long-lived lead session through a whole batch. The lead plans, briefs and merges, and subagents write the code. The operator rules on blocks and moves stages. The parts that made this work are tied to B2 by name, so B3 would start as a copy-edit of the B2 kit.

B3 runs while B2.a and B2.b finish, in its own worktree and offline. It has three parts, in this order:

1. **The reusable kit:** Turn the B2 operator and lead workflow into one kit that a new batch starts from a config file. B3 is its first user.
2. **The post-B2 fixes:** Fix the items held for after B2, and finish what B2 left half done.
3. **The LangGraph move:** Re-check offline whether a maintained model integration now qualifies, and build the integration offline if it does. The live probe, tracing and the pilot wait until B2 is done.

### Roles

| Role | B3 | What it does |
| --- | --- | --- |
| User | the user | Approves this plan, money, live steps, new dependencies, permission rules, the b3 guard and settings diff, tags and the final merges. |
| Operator | toq | Drives B3 stages, rules on blocks, runs the operator check, reviews, and never writes product code. |
| Failover operator | daz | Backs toq up. B2 comes first for daz. |
| Lead | b3-lead | Plans, briefs, reviews and merges on `b3`. Subagents write every line of product code. |
| Builders and reviewers | lead subagents | Work in their own worktrees, one branch each. |
| Design reviewer | olliz | Does a quick design review of kit fixes and plans before tests. |
| Sealed reviewer | none | seq stays out of B3 and is kept for the B2 post-run work. |

### Removed

- The B2 names in the launcher, watcher, hooks, persona and records. A batch config file names them instead.
- The local `.git/info/exclude` lines for `eval/results/p0/` and `eval/results/b2/`, once a `.gitignore` entry covers them on main. They go only after the B2 final merge.

### Fixed

- The post-B2 backlog. Phase 3 lists the items.
- The launcher's `next` command deletes the stage marker before the resume works. It will keep the marker until the resume succeeds.
- `data/semantic/databricks/sql/40_governance.sql` is git-ignored, so a fresh tree loses it. A setup step will write it.

### Added

- A batch config file that holds every name that differs between batches.
- A generic launcher, watcher and hook set that read the config.
- Templates for the lead persona, the records, the approval record, the stage report, the brief, the operator sheet and the operator check prompt.
- One operator playbook, so a new operator session reads one document.
- A live-readiness check that lists every missing live setup item in one run.
- A list of allow rules in each stage, checked against the settings before the stage starts.
- A cheat sheet that is generated from the plan's Stages table.
- A light CI run for docs-only and single-script fixes, with the full suite on the batch tip.
- One approvals file per batch that holds the user's exact words and their limits.
- Run results outside the tree, and a tag-time preflight of the start-of-run checks.
- Short stage notes, capped status lines, fixed builder report fields and a persona tool list that matches the real tools.
- A scaffold command that makes a new batch's folders and records from the templates.
- The LangGraph integration, built offline, if Phase 4 qualifies a model integration.

## Hard limits while B2 runs

These hold from B3's start until the user's B2 final merge. Every B3 brief copies them.

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls or Aura resets. Each one would change arm D's query history, load the shared warehouse, cost money, or break arm N mid-run.
- **No Docker tests:** OrbStack crashed from memory once, and B2 runs on this laptop. The full suite runs in CI.
- **Light load:** At most one builder and one reviewer subagent run at once. Builders run only their own tests by node id. B2's section cap counts wall time at $3.36 an hour, under the cap basis in the B2 go rules G4 and O-15. So B3 load that slows B2 costs B2 money. If the B2 lead or Genie slows while a B2 section runs, toq pauses the B3 builder until the section ends.
- **No B2 data:** B3 sessions never read the sealed folder, Codex logs, `eval/results/p0/`, `eval/results/b2/`, `runs-local/b2/` or B2's question files. There are two exceptions, and only toq runs them, read-only: toq's B2 failover check, and the Phase 1 check of B2's watcher log. Their output goes to `toq-checks.log`, never into B3 records. b3-lead and its subagents keep the full ban.
- **Hands off B2:** B3 never touches the `b2` branch, the `b2-start` tag, the B2 worktree and its hooks and settings, `runs-local/b2/`, or the `b2-lead` and `b2-watcher` tmux sessions.
- **Shared git:** B3 writes nothing under `.git/info` and changes no shared git config. It changes only its own branches and worktrees. Every B3 git command runs with `gc.auto=0`, so B3 never starts a git gc while B2 runs.
- **tmux:** Every B3 tmux command names its session by exact match, so no prefix can reach a B2 session.
- **Hooks before sessions:** No Claude session starts with the b3 tree as its project folder until the b3 hooks point at b3 paths. Phase 1 says how.
- **Pushes:** toq and b3-lead may push `b3` and `op/b3-*` branches, by the user's ruling of 2026-11-29. The right takes effect when the user approves this plan. Until then, nobody pushes either. They never force-push. Tags and the merge into main stay the user's.
- **Other user-only items:** New dependencies, except the seven named in `CLAUDE.md`, need the user. So do permission rule changes and changes to the b3 guard and settings files. Warehouse `1ad956697a680c71` is never touched.
- **No-stall rules:** Every brief copies the No stalls section of `CLAUDE.md`.

## Decisions

- **Branch from `b2-start`:** `b3` starts at tag `b2-start`, commit `e651856`. The user chose this on 2026-11-29. B2's kit code and its tests are on `b2`, not on main. After the tag, `b2` gets only docs commits, so `b3` can merge into main after the B2 final merge with conflicts in docs at most. Branching from main was dropped because main lacks the B2 kit and the benchmark code B2 runs.
- **toq manages, daz backs up:** The user chose toq on 2026-11-29. toq already knows the kit from its B2 failover role and its reviews. A fresh manager session was dropped, because it would have to learn the kit first.
- **B3 never edits `docs/b2/`:** The B2 records stay as B2 left them. B3's records live in `docs/b3/`.
- **The reusable kit comes first:** Every later phase then runs on the kit it is meant to prove. Building the kit last was dropped, because B3 would then run on a copy-edited B2 kit and the kit would get its first real use only in B4.
- **Hooks are retargeted first, from outside the b3 tree:** At `b2-start`, the guard, notify and worktree hooks name the B2 tree, its `-wp` and `-scratch` folders, `runs-local/b2/` and the `b2` branch. A session that loads them from the b3 tree would write permission notices into B2's watcher log, which the B2 lead copies into B2's blocked log, and would make subagent worktrees in B2's folder at the `b2` tip. So the first b3 commit retargets every one of those names. A session whose project folder is not the b3 tree makes it, such as a subagent of toq's own session, working on the b3 tree by path.
- **Bootstrap by a renamed copy:** The B3 lead cannot run on a kit that is not built yet. Phase 1 makes a small renamed copy of the B2 launcher and watcher, just enough to start b3-lead. Phase 2 builds the generic kit. At the stage stop after Phase 2, B3 moves to the generic kit and the copy is deleted. Having toq build the generic kit by hand before any lead runs was dropped, because the operator does not write product code.
- **Benchmark tools are optional modules:** The sealed area, the Codex runner, the question author and key checker agents, and the leak scan are benchmark-batch parts. The config turns them on. B3 runs with them off.
- **A stage-based record set stays the core:** The plan status, the board, the audit log, `blocked.md` and the stage stop marker worked in B2. The kit keeps them as they are and only removes the B2 names.
- **Questions never go in dialogs:** The B2 rule stays. The lead decides blocks itself and logs them. Hard limits go in `docs/b3/blocked.md`. toq settles them with daz first. A user-only question goes in a "### toq" entry in section 8 of this plan, and toq tells the user in text.
- **The live copy of this plan lives on `b3`:** After the user approves it, the lead's first commit puts this file on `b3`, and that copy carries the status. The main copy gets one line that points there.
- **LangGraph source of truth:** At `b2-start`, the LangGraph plan is the root `langgraph.md`. Main's `docs/plans/langgraph.md` is 24 lines newer. B3 reads main's copy as the source of truth. A Phase 3 item moves the file to `docs/plans/` on `b3` with main's text, and B3 records its results in that copy. Main's copy is not edited until the merge, so the merge has no drift. If main's copy changes before the merge, the b3 copy takes that change first.
- **A failed qualification ends the LangGraph track:** If no maintained adapter passes both offline blockers, B3 records the gap and keeps the current loop. It never writes a custom adapter, because `langgraph.md` treats a custom implementation of a library's job as a blocker.
- **LangGraph stays offline until B2 is done:** The live Gateway probe, its repeat through the framework, the tracing check and the three-arm pilot bill the model and share the warehouse. They need the user's go and a cost estimate, after the B2 final merge.

## Deliberately not doing

- **No B2 report work:** The relaxed-parse rescore, the S-1 point (4) mapping file, any B1 rescore with the B1 schemas, and the post-P0 question disclosures belong to the B2 report. They are done on `b2` after B2.b. If any later backlog item turns out to be needed by the B2 report, it moves to `b2` and leaves B3.
- **No `approval.md` wording on `b2`:** B2 kit items 4 and 5, the sealed-questions-in-git wording, stay with B2's final commit.
- **No live checks:** This covers the resource-name live checks, every AI Gateway call, the tracing check and the pilot. They come after B2.
- **No result export command:** The user has not picked an export format. It waits for that choice.
- **No `docs/plans/` cleanup on main:** The archive and backlog fold wait for the B2 final merge, as already ruled.
- **No new benchmark batch:** B3 builds and fixes. It runs no scored benchmark section.
- **No permission rule edits by agents:** The user adds the allow rules B3 needs and approves the b3 guard and settings diff.

## Phase 1: Set up B3

**Goal:** b3-lead runs in its own worktree on `b3`, with its watcher and safe hooks, and toq's operator check runs every tick. B2 sees nothing of it.

**Assumptions:** The user approves this plan, approves the b3 guard and settings diff, and adds the B3 allow rules.

**Checklist:**

- [ ] **Worktree:** toq creates `~/projects/neo4j-field/semantic-pharma-b3` on a new branch `b3` at tag `b2-start`, plus `-b3-wp` and `-b3-scratch` beside it.
- [ ] **Hooks first:** A builder that is a subagent of toq's session, so it does not run under the b3 tree's hooks, makes the first commit on `op/b3-bootstrap`. Every tree, folder, state path and branch name in the guard, notify and worktree hooks and in `.claude/settings.json` points at the b3 values. The push rule allows only `b3` and `op/b3-*`. olliz reviews this commit before anything else is built.
- [ ] **Builder allow rules first:** The builder edits and commits in the b3 tree, outside main's project folder, so its edits and git calls may prompt in toq's session. toq sends the user the exact allow rules the builder needs before the bootstrap starts, so the first build does not stall on a prompt.
- [ ] **Guard diff, approved in advance:** At about 05:50Z the user approved the b3 guard and settings diff in advance. The approval holds only if the diff points paths and branches at b3 and the push rule allows only `b3` and `op/b3-*`. Anything more goes back to the user. toq checks this before the merge.
- [ ] **Other files that point at B2:** At `b2-start`, these files outside `docs/` also name B2's tree or state:
  - `CLAUDE.md`, `.claude/personas/lead.md`, and `.claude/agents/builder.md`, `key-checker.md` and `question-author.md`;
  - `scripts/b2/worktree.py`, `fast_checks.py`, `ci_wait.py`, `codex-run.sh`, `codex-readcheck.sh` and `wait_b1.py`;
  - `scripts/live/guard.py`.
  Every b3 session and subagent reads `CLAUDE.md`, the persona and the builder agent. `codex-run.sh` writes to B2's watcher log. Before `start`, each file is retargeted to b3. Benchmark-only scripts and agents are made unreachable instead: the b3 guard refuses them, or the b3 persona and agents stop naming them. The user approved retargeting paths and names in `CLAUDE.md`, the persona and `.claude/agents/`, as section 8 records. Any other change to those files goes back to the user.
- [ ] **Rest of the bootstrap:** The same builder adds:
  - a renamed copy of the B2 launcher and watcher, with the `b3` branch, the `b3-lead` and `b3-watcher` tmux names, `runs-local/b3/` state and `docs/b3/` records;
  - a B3 persona that drops the B2 benchmark duties;
  - B3 records, and a short approval record that pins only the guard, the settings, CI, the launcher and itself, with no money rows;
  - CI that reads `origin/b3` where B2's reads `origin/b2`.
- [ ] **Review:** olliz does the quick design review before tests, with every suggested fix marked UNTESTED. `b3` advances only to a CI-green, reviewed commit.
- [ ] **Allow rules:** The user adds the allow rules for the B3 launcher commands. toq sends the exact list in text.
- [ ] **Checks before start:**
  - A search of the b3 tree for `semantic-pharma-b2`, `runs-local/b2` and a `b2` lead branch finds only intended hits, each listed with its reason. Only `eval/plans/*.yaml`, the B2 tests and `.github/workflows/b2.yml` may hit.
  - The B2 tree's guard files and settings hash the same before and after the B3 setup.
- [ ] **Start:** toq runs `setup` and `start` from the B3 tree. Then it schedules its B3 operator check cron, built from the B2 cron with B3 names. It writes to its own log, `semantic-pharma-b3-scratch/toq-b3-checks.log`, apart from the B2 `toq-checks.log`.

**Completion criteria:**
- `status` in the B3 tree shows the lead and watcher alive.
- The B2 `status` is unchanged, and B2's watcher log gained no line from a B3 session during setup and start.
- The B3 lead has read its plan and written its first board row.

## Phase 2: Build the reusable kit

**Goal:** A new batch starts from one config file and the templates, with no copy-edit of another batch's scripts or hooks.

**Checklist:**

- [ ] **Library check:** Search for a maintained tmux control library, such as `libtmux`, and record the result in the brief. A new dependency needs the user. Without one, tmux calls stay in the allowlisted shell seam.
- [ ] **Batch config:** One file per batch names the batch, branch, tree and folder paths, tmux sessions, state folder, records folder, persona, approval record, plan path, stage name pattern and optional modules. It is read at one boundary into a typed model, and a bad value refuses to start. No other file holds a batch name.
- [ ] **Generic launcher, watcher and hooks:** They keep every B2 behavior: the fixed session id, the dontAsk mode, the stage stop marker, the resume rate limit, the refusal to run two leads on one session, the hash check against the approval record, and the guard rules. Each behavior has a test. The hooks take their paths and branch from the config.
- [ ] **The `next` marker fix:** `next` keeps the marker until the resume succeeds.
- [ ] **Templates:** These cover the lead persona, the `CLAUDE.md` batch section, the approval record, the board, the audit log, `blocked.md`, the brief, the stage report, the operator sheet and its cheat sheet section, and the operator check prompt. The operator check prompt is a single template. The kit fills it from the batch config, so no operator edits it by hand for a new batch.
- [ ] **Live-readiness check:** In B2, each missing live setup item was found on its own: the host, then the role keys, then the grants, then the governance compile. Each gap was a separate stop and ruling. The kit gets one `ready` command instead.
  - The batch config lists the live setup items a batch needs, such as the host, the settings, the role keys, the grants and the compiled governance file.
  - `ready` checks every item and prints one line per item with its state and the fix. It never stops at the first gap, and it exits non-zero when any gap is found.
  - The launcher refuses to start a live stage until `ready` reports no gap for that stage.
  - It prints no secret or key value, only whether each item is present and valid.
  - In B3 it is built and tested offline only, with recorded fixtures for every check. Its first live run waits for "After B3".
  - On `b3`, the guard refuses every live script outright, by the user's ruling of 2026-11-29. Only the user can lift that rule, and a clean `ready` does not lift it.
- [ ] **Allow rules per stage:** Each stage in the plan's Stages table lists the allow rules it needs. A `rules` command compares that list with the settings files and prints each missing rule. Before a stage starts, the operator runs it and sends the user the exact missing rules in text. The lead then never stalls on a permission prompt partway through the stage. Agents still never edit permission rules.
- [ ] **Generated cheat sheet:** The plan template gets a Stages table, with one row per stage and step that gives its meaning and state. A `cheat-sheet` command writes the operator sheet's cheat sheet section from that table and the plan status line. A test checks that the committed section matches a fresh build. At each operator check, the operator runs the command, commits the section docs-only on the batch branch and pushes it in the same step. No other session takes part, and no one edits the section by hand. B2's operator sheet on main stays hand-edited until B2 ends.
- [ ] **Approvals file per batch:** The approval record template gains a "User words" table. Each row holds:
  - the date and time in UTC;
  - the user's exact words, quoted;
  - who relayed them, or "direct";
  - what the words cover;
  - their limits, such as a money cap, the steps or files named, and an end point;
  - what they do not cover.
  A row is added only from words the user wrote, and the operator checks each new row. The lead names the row when it acts on an approval. The launcher's hash check covers the file. At the switch-over, B3's approval record, `docs/b3/approval.md`, moves to this format, with rows for the 2026-11-29 plan, guard diff and section 8 approvals. `docs/b2/approval.md` is never changed.
- [ ] **Light CI for small fixes:** A new `.github/workflows/b3.yml` runs for `b3` and `op/b3-*` and uses the b3 folder names. `b2.yml` is not edited. A push whose diff is docs-only gets a fast job: ruff, the format check and the docs checks, with no tests. A push that adds or changes a stage file still gets the stage mypy run. A push that changes one script and its own tests gets a light run: ruff, the format check, mypy on the changed files and the changed tests by node id. Every other push, and the batch tip after each merge batch, gets the full suite. The full suite also runs before every stage end, tag and main merge. A red full suite on the tip blocks further merges until a fix lands. The user approved the new workflow, the docs-only job and the single-script light run, and sees the exact diff before it merges.
- [ ] **Results outside the tree:** In B2, every phase after the first tripped the tree check, because the results folder name did not match the ignore line. The batch config names a results folder outside the repo by default. The kit's `.gitignore` also ignores the whole in-tree results folder from day one. A test runs the tree check after a fake finished phase and finds it clean.
- [ ] **Tag-time preflight:** Before a tag, a `preflight` command runs the start-of-run checks twice. The first run uses an empty results folder. The second uses a fake finished phase. Both must pass before the tag.
- [ ] **Short stage notes:** A stage under an hour, or one that only waited on a block, gets a short note and the stage marker instead of the full stage report. The template holds both forms.
- [ ] **Capped records:** The plan status line and the board Now line hold only the current state. History goes to a dated revision log or to the audit log. A check warns when either line grows past 400 characters.
- [ ] **Builder report fields:** The builder agent template has fixed count fields: fast check exit 3s, denied calls, fix rounds and merge commits from the batch branch. The stage report template adds them up.
- [ ] **Persona tools:** The persona's tool list matches the session's real tools. A test checks each tool and command the persona names against the agent's tools and the allow rules. Read-only `shasum` and `git check-ignore` go in the stage allow-rule list for the user to add. Where a rule is not added, the persona names the substitute.
- [ ] **One ruling channel:** A ruling reaches the lead by cross-session message, stamped with `date -u`. When the lead cannot be reached by message, the operator falls back to `tmux send-keys -l` into the lead pane and confirms by keyword count, as in B2. The audit log notes each fallback. No other channel is used for a ruling.
- [ ] **Operator playbook:** One runbook in `docs/runbooks/` holds the operator rules B2 learned:
  - how to send a ruling by cross-session message, and, as the fallback, into the lead pane, and how to confirm it arrived;
  - counting dialog keywords only and never printing pane text;
  - never pressing Ctrl-c in the lead pane;
  - exact-match tmux targets;
  - the stage stop and `next` cycle;
  - settling blocks with the failover operator first;
  - user-only questions in a section 8 entry, told in text;
  - the five-step kit-fix flow;
  - running the cheat sheet command at each operator check;
  - running `rules` before each stage and `ready` before each live stage;
  - adding a "User words" row only from the user's own words;
  - passing full 40-hex SHAs to `ci_wait.py`;
  - treating the shared git common dir, its excludes and its config as operator-only;
  - learning `ci_wait.py --checked` and `--reviewed` before the first fix round;
  - reading a background task's output only after it ends;
  - background waits instead of foreground `sleep`;
  - `date -u` for every time label;
  - the hooks-before-sessions rule for a new tree.
- [ ] **Scaffold command:** `new <batch>` makes the records folder and the config from the templates and validates them. A test scaffolds a throwaway `b4` in a temp folder and checks that its config loads and its launcher refuses to start without an approved record.
- [ ] **Optional modules:** The benchmark-only parts load only when the config names them. A test shows that a batch with them off never imports them.
- [ ] **Switch over:** At the stage stop, B3 moves onto the generic kit, the bootstrap copy is deleted, and toq resumes the lead with `next`.

**Completion criteria:**
- B3 runs on the generic kit, and the bootstrap copy is gone.
- The scaffold test passes.
- The playbook covers each rule above.
- A test fails if a batch name such as `b2` or `b3` appears in a kit script or hook outside a config or a template.
- `ready` lists every gap from a recorded fixture with several gaps in one run, and the launcher refuses a live stage while any gap is open.
- `rules` lists the missing allow rules for a stage from a test settings file.
- The committed cheat sheet section matches a fresh build.
- B3's approval record uses the "User words" table.
- After the user sees the `b3.yml` diff, a docs-only push gets the fast job, a single-script push gets the light run, and the `b3` tip gets the full suite.
- The tree check is clean after a fake finished phase, and `preflight` passes both of its runs.
- The persona tool test passes, and the builder and stage report templates carry the count fields.

## Phase 3: Fix the post-B2 backlog

**Goal:** Every held item is fixed on `b3` or recorded with the reason it waits.

**Checklist:**

- [ ] **One backlog list:** The lead writes `docs/b3/backlog.md` from these sources: the seed list below, `docs/plans/b2-pretag-gaps.md`, `docs/plans/b2-pretag-findings.md`, the "Later" section of the B2 audit log, and the "After B1" list in main's `docs/plans/langgraph.md`. Each item gets an owner path, a size and a test. Items the B2 report must disclose are tagged "B3 code, B2 report only discloses". B2 question ids, question text and keys never enter it.
- [ ] **Fix the seed list:**
  - **Go rules:** The go rules show a row for an empty section. G1 reads the go-rule records after a resume. Both are tagged for B2 disclosure.
  - **Holdout audit:** The holdout-audit scan gives a useful result when every run is a holdout run, instead of skipping them all. It is tagged for B2 disclosure.
  - **Layer snapshot:** The records carry the real layer snapshot, not a fixed `none`. It is tagged for B2 disclosure.
  - **Report wording:** The report spells out "percent". Table 4's "partial: 0" and the SQL-quality "no Genie SQL" wording say what they mean. Both are tagged for B2 disclosure, unless the B2 report needs the fix first.
  - **Validator:** A unit with no tolerance fails validation.
  - **Manifest:** A test covers manifest validation.
  - **Leak scan:** The leak scan skips dropped questions.
  - **Key check:** The key check gets its own entry point.
  - **Arms:** `arms.yaml` gets a dry run.
  - **Genie error envelope:** The Genie error envelope carries `meta.sql`.
  - **`.gitignore`:** It covers `eval/results/p0/` and `eval/results/b2/`.
  - **Governance file:** Setup writes `40_governance.sql`, and a check confirms its snapshot.
  - **Stale runbook:** The DEV batch bullet is fixed.
  - **Codex runner:** The long line and the `infra_stop` name are fixed.
  - **Guard tests:** They gain rows for `--exec-path`, `--git-dir`, `--work-tree` and a second `-C`.
  - **Worktree hook:** It reports a failed cleanup.
  - **Pretag gaps:** S-8, S-10, S-11 and the six open gaps are fixed.
  - **Reviewer notes:** The open reviewer notes are fixed.
  - **LangGraph plan file:** It moves to `docs/plans/langgraph.md` on `b3`, with main's text.
- [ ] **mypy:** mypy strict covers every test module.
- [ ] **Each fix:** Each fix is one branch of about 400 changed lines at most, with a failing test first, one review, and green CI before the merge.

**Completion criteria:**
- Every backlog item is merged or marked with the reason it waits.
- No test module is exempt from mypy strict.
- CI runs the full suite green on the `b3` tip.

## Phase 4: Re-qualify a model integration, offline

**Goal:** A pinned, maintained adapter either passes both offline blockers on the SDK pair the lockfile resolves, or the gaps that still block it are recorded.

**Checklist:**

- [ ] **Freeze the baseline:** The lead tags nothing, but records the `b3` commit after Phase 3 as the parity baseline.
- [ ] **Check upstream:** Check the current `langchain-anthropic`, `anthropic` and `langgraph` releases against the two blockers in Phase 1 of `langgraph.md`:
  - every HTTP attempt, including a retry after a token refresh, is signed with a fresh Databricks token;
  - split SSE usage keeps the input and cache token counts.
  Record the versions, the release notes and the issues found.
- [ ] **Offline probes only:** Rerun the framework probe and the recorded Gateway fixtures in `qualification/`, through the SDK test transport, against the newest releases and with their own lockfile. Any case that calls the AI Gateway waits for "After B3". Nothing is added to the project's dependencies.
- [ ] **Go rule:** An adapter passes both blockers on the locked SDK pair. Then record the passing versions and move to Phase 5.
- [ ] **If either blocker still fails:** Record the gap, the maintained alternatives reviewed and the fallback, the current loop, in the `b3` copy of `docs/plans/langgraph.md`. The LangGraph track ends, and B3 ends after Phase 3's merge.

**Completion criteria:** `qualification/` shows the offline result on the pinned versions, and the Phase 1 status in the `b3` copy of `langgraph.md` is current.

## Phase 5: Integrate the framework agent and grader, offline

**Goal:** The LangGraph agent and grader pass the offline parity list in Phase 2 of `langgraph.md`, and keep every rule under its "Benchmark behavior to preserve" section.

**Assumptions:** Phase 4 passed. The user approves the new dependencies, at least `langgraph` and `langchain-anthropic`, before any build. toq asks in a section 8 entry and tells the user in text.

**Checklist:**

- [ ] **Model integration:** The project uses the qualified integration through shared configuration for evaluation, grading and the Gateway check. No module outside the model integration imports the Anthropic SDK, and a check enforces it.
- [ ] **Parity:** Every offline item in Phase 2 of `langgraph.md` passes against the Phase 4 baseline fixtures. Each rule under "Benchmark behavior to preserve" has a test.
- [ ] **Offline checks:** Dry runs for W, D and N, the archived scoring replay and the audit checks all pass.

**Completion criteria:** Every offline Phase 2 item in `langgraph.md` is checked, and the live items are listed as waiting for "After B3".

## After B3: live steps, each with its own go

These start only after the B2 final merge and the user's go, each with a cost estimate and a cap:

- the live Gateway probe, including any qualification case that calls the AI Gateway;
- the live Gateway repeat through the framework agent and grader, and the MLflow tracing check;
- the three-arm pilot in Phases 3 and 4 of `langgraph.md`;
- the resource-name live checks;
- the first live run of `ready`;
- the merge of `b3` into main.

The local exclude lines are removed at the main merge.

## Risks

- **Load on B2:** B3 work slows B2 runs and raises their wall cost. Mitigation: the light-load limit, and toq pauses B3 when B2 slows, hits a block, or needs daz at a stage stop.
- **Shared git:** The two trees share one `.git`. A B3 change to shared git state could trip B2's tree check, as BLK-32 did. Mitigation: B3 edits only b3-tree files and its own branches, never B2's tree or the shared `.git`, and never starts a gc.
- **Hooks reaching B2:** A session in the b3 tree with unretargeted hooks writes into B2's logs and folders. Mitigation: hooks first, from outside the b3 tree, plus the Phase 1 search and the B2 watcher log check.
- **Bootstrap drift:** The bootstrap copy and the generic kit could differ in behavior. Mitigation: the generic kit carries a test for each B2 behavior, and the switch happens at a stage stop.
- **Phase 4 stays blocked:** Upstream may not have fixed the blockers. Then B3 ends after Phase 3, and the result is recorded. That is a valid outcome.
- **B2 needs a backlog fix sooner:** If the B2 report needs a B3 fix, it moves to `b2`. Mitigation: the backlog list tags report-facing items, and daz decides.

## Done when

- [ ] B3 runs on the generic kit, and the scaffold test makes a valid `b4` config.
- [ ] The kit has `ready`, `rules`, `preflight`, the cheat sheet command, the "User words" table and the light CI runs.
- [ ] The operator playbook is in `docs/runbooks/`.
- [ ] Every backlog item is merged on `b3` or marked with the reason it waits.
- [ ] The `b3` copy of `langgraph.md` records the Phase 4 result, and Phase 5's offline items are checked if it passed.
- [ ] CI is green on the `b3` tip.
- [ ] B2 ran with no B3 interference. No B3 line appears in the B2 records or logs.

## Revision log

- **Rev 4, approved, 2026-11-29:** olliz wrote rev 4 at the user's request. It adds the B2 workflow lessons from daz and the B2 lead to Phase 2, as the user chose in toq's dialog. It applies toq's review of the first rev 4 draft: 2 high and 3 low findings. The user approved rev 4 in a dialog, and answered the section 8 question on single-script CI "yes". After toq's check, the user chose in a dialog: a ruling goes by cross-session message first, with `tmux send-keys -l` as the fallback.
- **Rev 3, approved, 2026-11-29:** daz wrote it at the user's request. Rev 2 applied toq's first review: 2 critical, 4 high and 6 low findings. Rev 3 applies toq's final review: 2 high and 3 low findings. At about 05:50Z the user said: "have toq do one more review and then the plan is approved. also approved the b3 guard and settings diff". So the plan is approved with rev 3. The user answered the section 8 scope question "yes".

## Section 8: questions for the user

### daz

- **Scope of the guard and settings approval, answered yes, 2026-11-29:** Does the user's approval of "the b3 guard and settings diff" also cover retargeting paths and names only in `CLAUDE.md`, `.claude/personas/lead.md` and `.claude/agents/`? The user answered "yes". Any change to those files beyond paths and names still goes back to the user.

### olliz

- **Light CI for single-script fixes, answered yes, 2026-11-29:** The user approved a new `b3.yml` with a fast job for docs-only pushes, and will see its exact diff before it merges. Should a push that changes one script and its own tests also get a light run, with only the changed tests by node id? The user answered "yes" in a dialog. The full suite still runs on the batch tip after each merge batch.

### toq

None yet.
