# B3 plan: a reusable operator kit, the post-B2 fixes, and the LangGraph move

**Status:** Draft, 2026-11-29. daz wrote it at the user's request. toq reviews it, then the user approves it. No B3 work starts before that approval.

## Summary

B2 showed that one operator session can drive one long-lived lead session through a whole batch. The lead plans, briefs and merges, and subagents write the code. The operator rules on blocks and moves stages. The parts that made this work are tied to B2 by name, so B3 would start as a copy-edit of the B2 kit.

B3 runs while B2.a and B2.b finish, in its own worktree and offline. It has three parts, in this order:

1. **The reusable kit:** Turn the B2 operator and lead workflow into one kit that a new batch starts from a config file. B3 is its first user.
2. **The post-B2 fixes:** Fix the items held for after B2, and finish what B2 left half done.
3. **The LangGraph move:** Re-check offline whether a maintained model integration now qualifies, and build the integration offline if it does. The live probe and the pilot wait until B2 is done.

### Roles

| Role | B3 | What it does |
| --- | --- | --- |
| User | the user | Approves this plan, money, live steps, new dependencies, permission rules, tags and the final merges. |
| Operator | toq | Drives B3 stages, rules on blocks, runs the operator check, reviews, and never writes product code. |
| Failover operator | daz | Backs toq up. B2 comes first for daz. |
| Lead | b3-lead | Plans, briefs, reviews and merges on `b3`. Subagents write every line of product code. |
| Builders and reviewers | lead subagents | Work in their own worktrees, one branch each. |
| Design reviewer | olliz | Does a quick design review of kit fixes and plans before tests. |
| Sealed reviewer | none | seq stays out of B3 and is kept for the B2 post-run work. |

### Removed

- The B2 names in the launcher, watcher, persona and records. A batch config file names them instead.
- The local `.git/info/exclude` lines for `eval/results/p0/` and `eval/results/b2/`, once a `.gitignore` entry covers them on main. They go only after the B2 final merge.

### Fixed

- The post-B2 backlog. Phase 3 lists the items.
- The launcher's `next` command deletes the stage marker before the resume works. It will delete it only after the resume succeeds.
- `data/semantic/databricks/sql/40_governance.sql` is git-ignored, so a fresh tree loses it. A setup step will write it.

### Added

- A batch config file that holds every name that differs between batches.
- A generic launcher and watcher that read the config.
- Templates for the lead persona, the records, the approval record, the stage report, the brief, the operator sheet and the operator check prompt.
- One operator playbook, so a new operator session reads one document.
- A scaffold command that makes a new batch's folders and records from the templates.
- The LangGraph integration, built offline, if Phase 4 qualifies a model integration.

## Hard limits while B2 runs

These hold from B3's start until the user's B2 final merge. Every B3 brief copies them.

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use or Aura resets. Each one would change arm D's query history, load the shared warehouse, or break arm N mid-run.
- **No Docker tests:** OrbStack crashed from memory once, and B2 runs on this laptop. The full suite runs in CI.
- **Light load:** At most one builder and one reviewer subagent run at once. Wall time counts toward B2's section cap at $3.36 an hour, so B3 load that slows B2 costs B2 money. Builders run only their own tests by node id.
- **No B2 data:** B3 sessions never read the sealed folder, Codex logs, `eval/results/p0/`, `eval/results/b2/`, `runs-local/b2/` or B2's question files.
- **Hands off B2:** B3 never touches the `b2` branch, the `b2-start` tag, the B2 worktree, the `b2-lead` or `b2-watcher` tmux sessions, or `.git/info/exclude`.
- **Pushes:** toq and b3-lead may push `b3` and `op/b3-*` branches, by the user's approval of 2026-11-29. They never force-push. Tags and the merge into main stay the user's.
- **Other user-only items:** New dependencies, except the seven named in `CLAUDE.md`, need the user. So do permission rule changes. Warehouse `1ad956697a680c71` is never touched.
- **No-stall rules:** Every brief copies the No stalls section of `CLAUDE.md`.

## Decisions

- **Branch from `b2-start`:** `b3` starts at tag `b2-start`, commit `e651856`. The user chose this on 2026-11-29. B2's kit code and its tests are on `b2`, not on main. After the tag, `b2` gets only docs commits, so `b3` can merge into main after the B2 final merge with conflicts in docs at most. Branching from main was dropped because main lacks the B2 kit and the benchmark code B2 runs.
- **toq manages, daz backs up:** The user chose toq on 2026-11-29. toq already knows the kit from its B2 failover role and its reviews. A fresh manager session was dropped, because it would have to learn the kit first.
- **B3 never edits `docs/b2/`:** The B2 records stay as B2 left them. B3's records live in `docs/b3/`.
- **The reusable kit comes first:** Every later phase then runs on the kit it is meant to prove. Building the kit last was dropped, because B3 would then run on a copy-edited B2 kit and the kit would get its first real use only in B4.
- **Bootstrap by a renamed copy:** The B3 lead cannot run on a kit that is not built yet. Phase 1 makes a small renamed copy of the B2 launcher and watcher, just enough to start b3-lead. Phase 2 builds the generic kit. At the stage stop after Phase 2, toq switches B3 to the generic kit and removes the copy. Having toq build the generic kit by hand before any lead runs was dropped, because the operator does not write product code.
- **Benchmark tools are optional modules:** The sealed area, the Codex runner, the question author and key checker agents, and the leak scan are benchmark-batch parts. The config turns them on. B3 runs with them off.
- **A stage-based record set stays the core:** The plan status, the board, the audit log, `blocked.md` and the stage stop marker worked in B2. The kit keeps them as they are and only removes the B2 names.
- **Questions never go in dialogs:** The B2 rule stays. The lead decides blocks itself and logs them. Hard limits go in `docs/b3/blocked.md`. toq settles them with daz first. A user-only question goes in a "### toq" entry in section 8 of the B3 plan, and toq tells the user in text.
- **The live copy of this plan lives on `b3`:** After the user approves it, the lead's first commit puts this file on `b3`, and that copy carries the status. The main copy gets one line that points there.
- **LangGraph stays offline until B2 is done:** The live Gateway probe and the three-arm pilot bill the model and share the warehouse. They need the user's go and a cost estimate, after the B2 final merge.

## Deliberately not doing

- **No B2 report work:** The relaxed-parse rescore, the S-1 point (4) mapping file and the post-P0 question disclosures belong to the B2 report. They are done on `b2` after B2.b. If any later backlog item turns out to be needed by the B2 report, it moves to `b2` and leaves B3.
- **No `approval.md` wording on `b2`:** B2 kit items 4 and 5, the sealed-questions-in-git wording, stay with B2's final commit.
- **No live checks:** This covers the resource-name live checks, the Gateway live probe and the pilot. They come after B2.
- **No result export command:** The user has not picked an export format. It waits for that choice.
- **No `docs/plans/` cleanup:** The archive and backlog fold wait for the B2 final merge, as already ruled.
- **No new benchmark batch:** B3 builds and fixes. It runs no scored benchmark section.
- **No permission rule edits by agents:** The user adds the allow rules B3 needs.

## Phase 1: Set up B3

**Goal:** b3-lead runs in its own worktree on `b3`, with its watcher, and toq's operator check runs every tick.

**Assumptions:** The user approves this plan, adds the B3 allow rules, and pushes nothing for B3 by hand.

**Checklist:**

- [ ] toq creates the worktree `~/projects/neo4j-field/semantic-pharma-b3` on a new branch `b3` at tag `b2-start`, plus `-b3-wp` and `-b3-scratch` beside it.
- [ ] One builder subagent, started by toq, makes the bootstrap on `op/b3-bootstrap`. That covers:
  - a renamed copy of the B2 launcher and watcher, with the `b3` branch, `b3-lead` and `b3-watcher` tmux names, `runs-local/b3/` state and `docs/b3/` records;
  - a B3 persona that drops the B2 benchmark duties;
  - B3 records, a short approval record that pins only the guard, the settings, CI, the launcher and itself, and no money rows;
  - a guard hook change that allows pushes to `b3` and `op/b3-*` only;
  - CI that reads `origin/b3` where B2's reads `origin/b2`.
- [ ] olliz does the quick design review before tests, with every suggested fix marked UNTESTED.
- [ ] CI is green on `op/b3-bootstrap`, toq approves it, and toq fast-forwards `b3` to it.
- [ ] The user adds the allow rules for the B3 launcher commands. toq sends the exact list in text.
- [ ] toq runs `launch.py setup` and `start` from the B3 tree, then schedules its operator check cron, from the B2 cron with B3 names.
- [ ] toq checks that nothing in the B3 setup can match the `b2-lead` or `b2-watcher` tmux names.

**Completion criteria:** `status` in the B3 tree shows the lead and watcher alive. The B2 `status` is unchanged. The B3 lead has read its plan and written its first board row.

## Phase 2: Build the reusable kit

**Goal:** A new batch starts from one config file and the templates, with no copy-edit of another batch's scripts.

**Checklist:**

- [ ] **Library check:** Search for a maintained tmux control library, such as `libtmux`, and record the result in the brief. A new dependency needs the user. Without one, tmux calls stay in the allowlisted shell seam.
- [ ] **Batch config:** One file per batch names the batch, branch, tmux sessions, state folder, records folder, persona, approval record, plan path, stage name pattern and optional modules. It is read at one boundary into a typed model, and a bad value refuses to start.
- [ ] **Generic launcher and watcher:** They keep every B2 behavior: the fixed session id, the dontAsk mode, the stage stop marker, the resume rate limit, the refusal to run two leads on one session, and the hash check against the approval record. Each behavior has a test.
- [ ] **The `next` marker fix:** `next` keeps the marker until the resume succeeds.
- [ ] **Templates:** These cover the lead persona, the `CLAUDE.md` batch section, the approval record, the board, the audit log, `blocked.md`, the brief, the stage report, the operator sheet and its cheat sheet section, and the operator check prompt.
- [ ] **Operator playbook:** One runbook in `docs/runbooks/` holds the operator rules B2 learned:
  - how to send a ruling to the lead pane and confirm it arrived;
  - counting dialog keywords only and never printing pane text;
  - never pressing Ctrl-c in the lead pane;
  - the stage stop and `next` cycle;
  - settling blocks with the failover operator first;
  - user-only questions in a section 8 entry, told in text;
  - the five-step kit-fix flow;
  - the cheat sheet flow;
  - background waits instead of foreground `sleep`;
  - `date -u` for every time label.
- [ ] **Scaffold command:** `new <batch>` makes the records folder and the config from the templates and validates them. A test scaffolds a throwaway `b4` in a temp folder and checks that its config loads and its launcher refuses to start without an approved record.
- [ ] **Optional modules:** The benchmark-only parts load only when the config names them. A test shows that a batch with them off never imports them.
- [ ] **Switch over:** At the stage stop, toq moves B3 onto the generic kit, removes the bootstrap copy, and resumes the lead with `next`.

**Completion criteria:**
- B3 runs on the generic kit.
- The scaffold test passes.
- The playbook covers each rule above.
- No script names `b2` or `b3` outside a config or a template.

## Phase 3: Fix the post-B2 backlog

**Goal:** Every held item is fixed on `b3` or recorded with the reason it waits.

**Checklist:**

- [ ] **One backlog list:** The lead writes `docs/b3/backlog.md` from these sources: the seed list below, `docs/plans/b2-pretag-gaps.md`, `docs/plans/b2-pretag-findings.md`, the "Later" section of the B2 audit log, and the "After B1" list in `docs/plans/langgraph.md`. Each item gets an owner path, a size and a test. B2 question ids, question text and keys never enter it.
- [ ] **Fix the seed list:**
  - **Go rules:** The go rules show a row for an empty section. G1 reads the go-rule records after a resume.
  - **Validator:** A unit with no tolerance fails validation.
  - **B1 rescore:** The rescore refuses a schemas-hash mismatch.
  - **Manifest:** A test covers manifest validation.
  - **Leak scan:** The leak scan skips dropped questions.
  - **Key check:** The key check gets its own entry point.
  - **Arms:** `arms.yaml` gets a dry run.
  - **Genie error envelope:** The Genie error envelope carries `meta.sql`.
  - **Report wording:** The report spells out "percent". It also gets toq's Table 4 and SQL-quality wording, unless the B2 report needs that first.
  - **Layer snapshot:** The layer snapshot is pinned and recorded.
  - **`.gitignore`:** It covers `eval/results/p0/` and `eval/results/b2/`.
  - **Governance file:** Setup writes `40_governance.sql`, and a check confirms its snapshot.
  - **Stale runbook:** The DEV batch bullet is fixed.
  - **Codex runner:** The long line and the `infra_stop` name are fixed.
  - **Guard tests:** They gain rows for `--exec-path`, `--git-dir`, `--work-tree` and a second `-C`.
  - **Worktree hook:** It reports a failed cleanup.
  - **Pretag gaps:** S-8, S-10, S-11 and the six open gaps are fixed.
  - **Reviewer notes:** The open reviewer notes are fixed.
- [ ] **mypy:** The 16 test modules under `ignore_errors` pass mypy strict, and their entries are removed.
- [ ] **Each fix:** Each fix is one branch of about 400 changed lines at most, with a failing test first, one review, and green CI before the merge.

**Completion criteria:**
- Every backlog item is merged or marked with the reason it waits.
- The `ignore_errors` list in `pyproject.toml` is empty.
- CI runs the full suite green on the `b3` tip.

## Phase 4: Re-qualify a model integration, offline

**Goal:** A pinned, maintained integration either passes the Phase 1 checks in `docs/plans/langgraph.md`, or the gaps that still block it are recorded.

**Checklist:**

- [ ] **Freeze the baseline:** The lead tags nothing, but records the `b3` commit after Phase 3 as the parity baseline.
- [ ] **Check upstream:** Check the current `langchain-anthropic`, `anthropic` and `langgraph` releases against the two known blockers:
  - a retry after a token refresh must carry a fresh Databricks token;
  - split SSE usage must keep the input and cache token counts.
  Record the versions, the release notes and the issues found.
- [ ] **Rerun the probes:** Rerun the pinned Gateway probe and the framework probe in `qualification/` against the newest releases, with their own lockfile. This adds nothing to the project's dependencies.
- [ ] **If both blockers clear:** Record the passing versions and move to Phase 5.
- [ ] **If either still fails:** Record the gap, the maintained alternatives reviewed and the fallback, the current loop, in `docs/plans/langgraph.md`. B3 ends after Phase 3's merge.

**Completion criteria:** `qualification/` shows the result on the pinned versions, and `docs/plans/langgraph.md` Phase 1 status is current.

## Phase 5: Integrate the framework agent and grader, offline

**Goal:** The LangGraph agent and grader pass the offline parity checks in Phase 2 of `docs/plans/langgraph.md`.

**Assumptions:** Phase 4 qualified an integration. The user approves the new dependencies, at least `langgraph` and `langchain-anthropic`, before any build. toq asks in a section 8 entry and tells the user in text.

**Checklist:**

- [ ] **Model integration:** The project uses the qualified integration through shared configuration for evaluation, grading and the Gateway check. No benchmark module imports the Anthropic SDK directly.
- [ ] **Benchmark rules:** The serial tool order, the turn cap and both of its endings, the retry rules, the records and the transcripts match the baseline fixtures. Each rule under "Benchmark behavior to preserve" has a test.
- [ ] **Offline checks:** Dry runs for W, D and N, the archived scoring replay and the audit checks all pass.
- [ ] **Ruff ban:** The Ruff ban on `anthropic` outside the integration module is on.

**Completion criteria:** Every Phase 2 item in `docs/plans/langgraph.md` that can run offline is checked, and the live items are listed as waiting.

## After B3: live steps, each with its own go

These start only after the B2 final merge and the user's go, each with a cost estimate:

- the live Gateway probe;
- the three-arm pilot in Phases 3 and 4 of `docs/plans/langgraph.md`;
- the resource-name live checks;
- the merge of `b3` into main.

The local exclude lines are removed at the main merge.

## Risks

- **Load on B2:** B3 work slows B2 runs and raises their wall cost. Mitigation: the light-load limit, and toq pauses B3 when B2 hits a block or a stage stop needs daz.
- **Shared git:** The two trees share one `.git`. A B3 change to shared git state could trip B2's tree check, as BLK-32 did. Mitigation: B3 never edits `.git/info/exclude`, hooks or config. It changes only its own branches.
- **Bootstrap drift:** The bootstrap copy and the generic kit could differ in behavior. Mitigation: the generic kit carries a test for each B2 behavior, and the switch happens at a stage stop.
- **Phase 4 stays blocked:** Upstream may not have fixed the blockers. Then B3 ends after Phase 3, and the result is recorded. That is a valid outcome.
- **B2 needs a backlog fix sooner:** If the B2 report needs a B3 fix, it moves to `b2`. Mitigation: the backlog list marks report-facing items, and daz decides.

## Done when

- [ ] B3 runs on the generic kit, and the scaffold test makes a valid `b4` config.
- [ ] The operator playbook is in `docs/runbooks/`.
- [ ] Every backlog item is merged on `b3` or marked with the reason it waits.
- [ ] `docs/plans/langgraph.md` records the Phase 4 result, and Phase 5's offline items are checked if it qualified.
- [ ] CI is green on the `b3` tip.
- [ ] B2 ran with no B3 interference. No B3 entry appears in the B2 records.

## Section 8: questions for the user

### toq

None yet.
