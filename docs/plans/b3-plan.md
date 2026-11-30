# B3 plan: benchmark improvements after B2

**Progress, 2026-11-30T01:28Z:** Stage O5, under rev 10 and the rev 11 note. `b3-families` is merged as `6baaa898`, and the stage-end full run comes next. The rest of this line is from 01:10Z. seq found pre-registration 1.7 READY, and 1.8 folds in seq's 7 wording items under olliz's ruling, with no rule change. 1.9 puts the D−N rows by skill group back in B3's report, by the user's decision, as a code item before the batch tag. `b3-families` fix round 1 is back at `4bc72921` and goes to a fresh reviewer. The rest of this line is from 00:53Z. Tuning moves to B4 by the user's decision of about 00:45Z. The user then made three cuts: code keeps only the fixes that change a score, Haiku leaves the benchmark, and the W screen is dropped. Pre-registration 1.7 folds them in, with olliz's rulings and gogogo's C1 to C5. Sonnet runs W, K, D and N once each on 90 scored questions, with D and N as B2's layers as deployed. That is 360 runs plus 30 calibration runs, about $84. Calibration's pass line is 12 of 30. `b3-families` is in fix round 1 against 1.7. The rest of this line is from 00:46Z and older. At about 23:49Z the user chose more work for tonight: the scoring rows, the direct API code offline, four read-only audits, the tuned layer plan doc and seq's review of two docs. `eval-budget-5`, `eval-budget-6` and `direct-api` are merged. All four audits are done. `b3-families` is building, trimmed to the one tested family. The pre-registration is at version 1.6. Version 1.5 folds in the user's design decisions of 2026-11-30 on gogogo's review, recorded in `docs/b3/review-v2.md`, with olliz's control draw and calibration rulings. The batch is now 1 run per question, 180 candidates, a calibration step that needs the user's go, about 795 runs and $142. Branches not green and reviewed by 02:00Z stay pushed, unmerged. The stage end is at 02:00Z and the clean stop by 03:00Z. The question pool waits for the next session. The cheat sheet below holds the history.

**Status:** Approved, rev 5, 2026-11-29. The user approved it at about 08:46Z in daz's dialog, choosing "Approve rev 5". This plan holds only the work toq manages in B3. The earlier B3 plan, rev 4, with the LangGraph move and the full reusable kit, is now future work in `docs/plans/b3-plan-future.md`. Its Phase 1 setup work carries on here.

## Cheat sheet: stages and steps

As of 2026-11-30 00:06Z, b3 at 1ce489bc, with the user's choices of about 23:49Z for the rest of tonight. The sources are this plan, with its phases, checklists, section 8 and the revision log through rev 10. The other sources are `docs/b3/board.md`, the stage files in `docs/b3/stages/` and `docs/b3/blocked.md`.

Every B3 stage is offline, so each is named O. B3 has no live stage. Each live step waits for "After B3" and its own go from the user. A stage ends when its planned work is done, or at a clean stop the operator asks for. The lead then writes `docs/b3/stages/stage-<name>.md` after a green full run. The lead keeps this sheet current at each stage break.

| Stage | What happens | State |
|---|---|---|
| O1 | B3 starts. The backlog list is written. | Done. Ran 09:28Z to 09:43Z. It ended early, because every track waited on the operator for BLK-1 to BLK-3. Its full run was red on the two known bootstrap tests only. |
| O2 | The light kit and the first backlog fixes. | Done. Ran 10:10Z to 15:30Z. 17 branches merged, and Phase 2 was Complete at 11:59Z. The B2 diagnosis was written. Full run 46278333973 on `4972396c` is green. |
| O3 | More backlog fixes, then tonight's first clean stop. | Done. Ran 15:30Z to 16:52Z. 6 branches merged in 4 merge commits. Full run 46286131131 on `bee0d30c` is green. |
| O4 | The metrics, fix 1 and the Phase 4 harness briefs. | Done at 21:44Z. 11 branches merged, through `stage-mypy-2` at 21:36Z. The first full run, 46311826781, was red only in Stage mypy, and `stage-mypy-2` fixed it. The full run 46313494795 on `801c44f3` is green. `docs/b3/stages/stage-O4.md` holds the record. |
| O5 | The rest of tonight's work, then the clean stop. | In progress since 21:44Z. `eval-budget-4` and `haiku-harness` merged. Pre-registration versions 1.1 and 1.2 are in. At about 23:49Z the user chose more work: `eval-budget-5`, then `b3-families`, and `direct-api` beside them, all started before 01:00Z. Four audits run one at a time, and their findings go to `docs/b3/audits/`. The lead writes the tuned layer plan doc. It runs to 03:00Z on 2026-11-30, when the laptop goes offline. Fix rounds may start until 02:00Z. 02:00Z to 03:00Z is the stage-end full run and the stage file. At 03:00Z every branch is merged or pushed, and the board's "What is left" line names the rest. |
| After B3 | The live steps, each with its own go and cost cap. | Not started. These include the first live `ready` run, the model check, the W trial, the pilot, the scored batch and the merge of `b3` into main. |

| Step | Plain meaning | State |
|---|---|---|
| Phase 1 | Set up B3: the worktree, the bootstrap, light CI, the B2 read-only fence and the approval record. | Done at 09:29Z. Bootstrap and light CI at `c516f361`. Fence at `2829f25b`. APPROVED record at `9cfcafa7`. |
| Phase 2 | A light kit: the batch config, the `ready` check, the `rules` check and results outside the tree. | Done at 11:59Z. `batch-config` `5798ff30`, `launch-config` `be983f69`, `rules` `a42c970d`, `ready` `d4595777`, `grants` `8ec6e890` and `launch-pin` `7159c861`. toq re-pinned the launcher files in `83cf5ad8`. |
| Backlog list | One list of the post-B2 benchmark fixes. | Done at 09:37Z with 27 items. Items 28 to 34 were added later. |
| Backlog 1 to 10 | The first fixes: go rules, holdout audit, layer snapshot, query-history route, report wording, validator, leak scan, key check and the arms dry run. | Done in O2. Item 7 needed no branch, because a test already covered it. |
| Backlog 11 and 17 | The Genie error envelope, and the model temperature. | Closed with no branch at 15:30Z and 15:41Z. Item 11 could not fit the test ratio, and item 4 covers its runs. Opus refuses a temperature, so every arm runs at the model's fixed sampling. |
| Backlog 12, 14 and 24 | The `.gitignore`, the `next` marker and the runbook's holdout scoring steps. | Done. Item 14 merged in `launch-config`. Items 12 and 24 were done at 19:39Z with no branch. |
| Backlog 16, 18, 20, 21 and 26 | Extract spend, the metric view route, the parse and compare fixes, and the lenient score. | Done in O3. `extract-cap` and `route-metric-views` merged as the pair `72317cde`. `lenient` merged as `30e3684c`. `parse-compare` and `lenient-wire` merged as the pair `3579801b`. |
| Backlog 13, 15, 22, 23, 25 and 27 | Six low-value fixes. | Deferred to B4 by the user's choice under rev 8. |
| Backlog 19 | The six open knowledge gaps in both layers. | Moved to B4 with tuning by rev 11, at 2026-11-30T00:46Z. Held. Fixing them changes both deployed layers, which needs a redeploy After B3. Untuned D must stay the B2 layer as deployed. It joins the tuned layer plan, and its brief `docs/b3/briefs/knowledge-gaps.md` is the starting point. |
| Backlog 34 | Table 12 takes any number of sections. | Done. `drift-sections` merged as `9e074f8c` at about 17:22Z. |
| B2 diagnosis | Why the layers tied in B2, from the B2 run records. | Written at 15:30Z in `docs/b3/b2-diagnosis.md`. It waits for seq's review. H1 held. H2 held for knowledge and outcome, and is unclear for the SQL text. H3 held in part. H4 held for the main model. |
| Context and cost metrics | Backlog 28 to 32: context size, ratios, precision, platform cost and small against large model. | Done at 18:56Z. `eval-budget-2` `a849a01d` raised the `eval` budget to `(8557, 7922)`. `context-cost` `cba1cc64`, `context-ratios` `fbd9f87c` and `context-precision` `b5d500e3` merged. `stage-mypy-1` `325a250a` fixed the stage mypy error. |
| B2 numbers | Backlog 33: the new metrics run on the archived B2 records. | Done at 20:27Z, in the diagnosis's "B2 numbers on `b3`" section. Every number in B2's own report came out the same. toq deleted the protected scoring copy at 20:36Z. |
| Design file | `docs/b3/benchmark-design.md`: the arms, models, pool rules, size and tuned layer plan. | Drafts committed and updated to rev 10 at 20:40Z. They wait for seq's review. |
| Pre-registration | `docs/b3/preregistration.md`: every hypothesis, test and threshold, fixed before any scored run. | A draft was committed at 19:30Z and updated to rev 10 at 20:40Z, with olliz's three points. seq reviewed it at `8f7f8261` and asked for changes: 7 MUSTs, 6 SHOULDs and 4 NITs. Version 1 at `6ec95b05` folds them all in. seq re-checked it at about 23:00Z: READY, with M1 to M7 closed and 4 SHOULDs and 2 NITs left. olliz accepted the defaults for M5, M6, S3, S2 and M4. toq withdrew the M3 "no batch" default. Version 1.1 folds in those rulings, the fallback rows under Models, and seq's open SHOULDs and NITs. Version 1.4, at 2026-11-30T00:10Z, adds the W-miss check from gogogo's rank 1, on olliz's GO with seq's guards. seq found it READY. Version 1.5, at 2026-11-30T00:30Z, folds in the user's decisions 1 to 11: one tested family of 6 Sonnet gaps among W, K, T and N, no readiness fallback, 1 run per question, the control group, the calibration step and the extractor check. Every other row is descriptive. Version 1.6, at 2026-11-30T00:45Z, folds in seq's re-check of 1.5 under olliz's rulings: A1 to A3 are directional rows on the two-sided p, the control key check comes after the draws, and the planning spreads are fixed from B2. Version 1.7, at 2026-11-30T00:53Z, folds in the user's three cuts, olliz's rulings on them and gogogo's C1 to C5. Sonnet runs W, K, D and N on 90 scored questions. D and N are B2's layers as deployed. There is no W screen, draw, control group or Haiku, and the calibration pass line is 12 of 30. Hypothesis 8 is dropped with Haiku. In the next session, a one-page version 2 with a run manifest fills the slots and is hashed before the first scored run. Hypothesis 8 is Haiku against Sonnet on the same questions, replicates and arms. Any B3 to B2 comparison is descriptive. |
| Models | The main model and the weaker model. | Set by rev 10 at about 20:35Z. claude-sonnet-5-5 runs every arm. claude-haiku-5-5 runs W, tuned D and N, with untuned D if tuned D is not ready. toq restored that user decision at about 23:00Z. If tuned D is not ready, both models run untuned D in its place, by olliz's ruling. Sonnet then drops only A1 and B1 to B4, which compare the two D arms. Tuned D's readiness is a four-part test run before the first scored run. Gateway service for each model is a check for After B3. |
| Size | Questions and replicates. | Set by rev 10: 60 scored questions with 2 replicates, a detectable gap of about 0.13. The estimate is about 1,090 runs and about $190, from B2's per-run costs scaled by each model's prices, against 3,020 runs and about $943 before. At 2026-11-30T00:05Z, olliz's DS9 ruling sets ceil(25 / s) candidates per stratum, 60 to 80. At s = 0.38 the W trial is 198 runs, so the estimate is about 1,160 runs and about $205. |
| Arms | The arms in the B3 batch. | Set by rev 10: W, untuned D, tuned D (T), N and the knowledge-only arm K. The Genie-only and graph-only arms are dropped. |
| Fix 1, `uc-context` | Tuned arm D's one-call Unity Catalog context tool, offline code. | Done. Merged alone as `5fce34a9` at 20:16Z, under olliz's test ratio waiver of 1.60 for 237/148. `semantic-budget` `c659f5e2` raised the `semantic` budget first. Untuned D keeps its B2 tools. |
| `new-arms` | Harness code for arms T and K, with B2's W, D and N pinned whole. | Done. Merged alone as `bcbc8d96` at 21:12Z, under olliz's test ratio waiver of 1.71 for 190/111 and condition (C). It fits the `eval` source budget of 8557, at 8556. Tuned D is arm T in `eval/config/arms.yaml`, and K is the knowledge-only arm. |
| `eval-budget-3` | The `eval` budget raise for the Haiku harness. | Done at 21:19Z. `a37ec010` set `(8586, 7922)`, for `haiku-harness` only, by olliz's GO. |
| `eval-budget-4` | The second `eval` budget raise for the Haiku harness. | Done at 22:15Z. `085174f2` set `(8596, 7948)`, for `haiku-harness` only, as olliz confirmed at 21:40Z. |
| Haiku harness | `eval/config/haiku/harness.yaml` from main, with the higher Haiku price for prompts over 100K tokens. | Done at 22:25Z. `787c52a0` merged the reviewed tip `033c815c`, after one nit pass. olliz's three MUSTs of 21:40Z are met: 67 added test lines against 68, a ratio of 1.155, and a diff of 183 lines against 190. Each call is priced on its own card. |
| Scoring and report rows | The rows for the new hypotheses. | Started tonight, by the user's choice at about 23:49Z. olliz withdrew its no. `eval-budget-5` is done: merged in `1ce489bc` at about 2026-11-30T00:06Z, `(8691, 8061)` for `b3-families` only, on olliz's GO. Its `b3` CI run is green. The `b3-families` builder started at 00:06Z on `1ce489bc`. Its brief follows pre-registration version 1.2, with rule 7's selection note from version 1.3. olliz pre-approved one follow-up raise if it stops on the budget alone. If it is not green and reviewed by 02:00Z, it stays pushed, unmerged. At 2026-11-30T00:25Z it was trimmed to pre-registration 1.5: the one family of 6 Sonnet gaps at 1 run, every other row descriptive. **`b3-families` done, 2026-11-30T01:28Z:** It was merged as `6baaa898` after 2 fix rounds, under pre-registration 1.9: A1 to A6 on W, K, D and N, with Holm over those 6, the aiming label, the ceiling and "recorded cost". **Open, next session:** One follow-up branch adds the D−N rows by skill group with the stratified bootstrap, under 1.9's 4 conditions, before the batch tag. |
| Audits | Four read-only audits: custom parsing, untyped values between modules, agent libraries left unused, and the benchmark design. | Asked for by the user at about 23:49Z. Brief `docs/b3/briefs/audits.md`. One `reviewer` subagent per theme, one at a time. Findings only, in `docs/b3/audits/<theme>.md`. olliz triages them into the next session's backlog. The parsing audit started at 23:57Z and is done at 2026-11-30T00:05Z, in `docs/b3/audits/parsing.md`. The types audit started at 00:06Z. |
| Tuned layer plan | The knowledge gaps and the fix for each layer, from dev questions only, with equal tuning budgets for D and N. | Moved to B4 by rev 11, at 2026-11-30T00:46Z. Drafted. Backlog 19 joins it. The redeploy waits for After B3. The user chose at about 23:49Z that the lead writes it tonight, docs only, and olliz reviews it. The draft `docs/b3/tuned-layer-plan.md` went to olliz at 2026-11-30T00:08Z, with five questions. |
| Question pool | A new frozen pool, written offline by question author subagents. | Not started. By the lead's call at 22:26Z, the whole pool waits for the next session. Its 3 to 5 hour estimate does not fit before 02:00Z. Codex questions wait for After B3. |
| Direct Anthropic API | The next session's first item: the runner and the scoring extractor call the Anthropic API directly, in place of the AI Gateway. | Started tonight as offline code. The user gave the go on the reversal at about 23:49Z. `direct-api` built from 23:57Z: the runner and its preflight, with a `route` setting whose default stays `gateway`. It stopped unpushed at 2026-11-30T00:07Z on the `eval` line budget alone, and `eval-budget-6` is briefed for it. Its review runs on the unpushed tip. `eval-budget-6` merged as `1215fdc6` at `(8780, 8217)`, and `direct-api` merged at 2026-11-30T00:33Z after 2 fix rounds and a nit pass, CI green. The scoring extractor follows in `direct-api-extract`, because `b3-families` owns `scoring/cli.py` tonight. The key, the guard and settings change, and the paid smoke call stay the user's. See "Next session, first item: the direct Anthropic API". |
| Blocked list | Hard limits that wait on the operator or the user. | None open. BLK-1 to BLK-5 are closed. |

B3 is in stage O5. Nothing live runs before After B3.

## Summary

B2.a showed the Databricks and Neo4j layers tied on accuracy, at 0.737 strict each against 0.684 for the raw warehouse. Neither gain is significant. The likely reason is the benchmark's design, not the platforms:

- 34 of 38 headline questions scored the same on all three arms. 25 were fully right everywhere, and 9 failed everywhere.
- The design's smallest detectable gap was 0.18 to 0.27. The real gaps were about 0.05.
- Arm N called its graph once a run, then answered 22 of 23 cross-source questions with one SQL query on the warehouse. Arm D skipped Genie on 26 of 38 runs. Both layers mostly served as a lookup, and the same model then wrote the answer in SQL on the same warehouse.
- The arms did differ on speed, effort and safety. Those were only descriptive outcomes in B2.

These points are from the B2 report draft 1 on main. The cause is still a hypothesis until Phase 3 checks it against the B2 run records.

On 2026-11-29 at about 08:20Z the user changed B3. B3 drops all LangGraph work and does only benchmark improvements. B3 sessions may read B2 data. seq helps as an independent reviewer, and the user cleared seq's history for that.

B3 runs in its own worktree, offline, while B2 finishes. It has four parts, in this order:

1. **Set up B3:** The bootstrap kit, already merged, and the start of b3-lead.
2. **A light kit:** Only the four kit parts the next benchmark batch needs.
3. **The benchmark backlog:** Fix the post-B2 benchmark items, and check from the B2 records why the layers tie.
4. **The next benchmark design:** Build the improved benchmark offline, ready for a scored batch after B2.

### Roles

| Role | B3 | What it does |
| --- | --- | --- |
| User | the user | Approves this plan, money, live steps, new dependencies, permission rules, guard and settings diffs, tags and the final merges. |
| Operator | toq | Drives B3 stages, rules on blocks, runs the operator check, reviews, and never writes product code. |
| Failover operator | daz | Backs toq up. B2 comes first for daz. |
| Lead | b3-lead | Plans, briefs, reviews and merges on `b3`. Subagents write every line of product code. |
| Builders and reviewers | lead subagents | Work in their own worktrees, one branch each. |
| Design reviewer | olliz | Does a quick design review of kit fixes and plans before tests. |
| Independent reviewer | seq | Reviews the Phase 3 diagnosis, the Phase 4 design, the pre-registration and the new question pool. The user cleared seq's history on 2026-11-29, so seq starts with no B3 or design history. seq reads the records and the design files before any author's notes. |

### Fixed

- The post-B2 benchmark backlog. Phase 3 lists the items.
- The arm D route and SQL-quality rows that B2 leaves as lower bounds. They gain a path that reads Genie's statements from query history.
- The launcher's `next` command deletes the stage marker before the resume works. It will keep the marker until the resume succeeds.
- `data/semantic/databricks/sql/40_governance.sql` is git-ignored, so a fresh tree loses it. A setup step will write it.
- The B3 ban on B2 data becomes a read-only fence. Phase 1 builds it.

### Added

- A diagnosis of the B2 tie, from the B2 run records.
- New arms: a knowledge-only arm and two layer-only arms.
- A model list: claude-sonnet-5-5 as the main model and claude-haiku-5-5 as the weaker one, by rev 10.
- Pre-registered hypotheses for accuracy, speed, cost and safety, each with a test.
- A power estimate from B2's spread that sets the number of questions and replicates.
- A question pool pipeline that picks questions on arm W only, from a pool frozen and hashed before any arm sees it.
- An offline plan for a tuned layer, measured on dev questions only.

## Hard limits while B2 runs

These hold from B3's start until the user's B2 final merge. Every B3 brief copies them.

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets. Each one would change arm D's query history, load the shared warehouse, cost money, or break arm N mid-run.
- **No Docker tests:** OrbStack crashed from memory once, and B2 runs on this laptop. The full suite runs in CI.
- **Load:** At most five builders and two reviewer subagents run at once. The user raised this from one builder and one reviewer on 2026-11-29 at about 15:40Z, after B2 completed and stopped, then to five builders at about 16:30Z to speed B3 up. Builders run only their own tests by node id. Builders that run at the same time take items that touch different files. Phase 4 design and question writing may run beside Phase 3. The lead merges each branch after a clean `git merge b3` and green CI. Two reviewed branches may merge as one octopus merge, `git merge --no-ff <shaA> <shaB>`, when both hold the current `b3` tip, their changed files do not overlap, and neither changes a module the other imports. The `b3` push CI then tests the pair. If that CI is red, the lead reverts the pair merge with `git revert -m 1`, and nothing else merges until `b3` is green. A budget FAIL on the `b3` push CI is handled like a red run: the lead reverts the pair, logs it, and the second branch merges alone after it cuts lines. If the guard refuses the octopus form, branches merge one at a time.
- **B2 data is read-only:** By the user's approval of 2026-11-29, B3 sessions may read these B2 data paths and no others: `eval/results/b2/`, `eval/results/p0/`, `runs-local/b2/`, B2's question files, B2's records in `docs/b2/`, the sealed folder `semantic-pharma-b2-sealed` and the B2 answer keys. The B2 lead's transcripts and the Codex logs stay closed. The user chose to open the sealed folder and the answer keys now, read-only, while B2.b runs. This is an allow-list, not a read of the whole B2 tree or its scratch folder. `.env`, `b2-live.env`, any other `*.env` file and any credential or settings file stay refused. B3 sessions never write, commit, run git or tmux against the B2 tree, `b2`, `b2-start` or the B2 sessions. Phase 1 makes the guard enforce this. toq's B2 failover checks keep their own rules, including never reading the sealed folder.
- **Hands off B2:** B3 never touches the `b2` branch, the `b2-start` tag, the B2 worktree and its hooks and settings, or the `b2-lead` and `b2-watcher` tmux sessions. B3 sends no message to the B2 lead.
- **Shared git:** B3 writes nothing under `.git/info` and changes no shared git config. It changes only its own branches and worktrees. Every B3 git command runs with `gc.auto=0`, so B3 never starts a git gc while B2 runs.
- **tmux:** Every B3 tmux command names its session by exact match, so no prefix can reach a B2 session.
- **Hooks before sessions:** No Claude session starts with the b3 tree as its project folder until the b3 hooks point at b3 paths.
- **Pushes:** toq and b3-lead may push `b3` and `op/b3-*` branches. They never force-push. Tags and the merge into main stay the user's.
- **Other user-only items:** New dependencies, except the seven named in `CLAUDE.md`, need the user. So do permission rule changes and changes to the b3 guard and settings files. Warehouse `1ad956697a680c71` is never touched.
- **No-stall rules:** Every brief copies the No stalls section of `CLAUDE.md`.

## Decisions

- **B3 is benchmark work only:** The user chose this on 2026-11-29: "drop making any of the langraph changes and focus only on benchmark improvements". The LangGraph move and the full reusable kit are future work in `docs/plans/b3-plan-future.md`. They need a new plan and the user's approval before any work starts.
- **The sealed folder and answer keys open now:** The user chose "Open now, read-only" in daz's dialog on 2026-11-29. Keeping them closed until B2.b scoring froze was dropped. B2's audit trail will show that B3 could read the answer keys before B2.b scoring was frozen. B3 cannot change B2's scores, because B2 scoring is fixed code on `b2` and B3 has no write path to the B2 tree.
- **No B3 finding flows back into B2 early:** Until B2.b scoring is frozen, no B3 session sends a finding about B2's questions, answer keys or scoring to any B2 session: the B2 lead, quick, or daz in its B2 role. After that, such a finding goes to quick as a disclosure item only, never as a rescore. The diagnosis and any answer-key check wait until B2.b is scored.
- **Question authors never read B2's questions:** The B3 pool authors never read the B2 sealed folder, the B2 answer keys or B2's question files, so they cannot write near copies. The diagnosis may read all of them. The briefs keep the two scopes apart.
- **Diagnose before designing:** The tie's cause is a hypothesis from summary numbers. Phase 3 checks it in the run records first, and Phase 4 builds on what holds. Designing straight from the hypothesis was dropped, because a design aimed at a wrong cause wastes a scored batch.
- **Pick questions on arm W only:** New questions are kept when the raw warehouse fails them in a trial, never because one layer wins. Picking on layer results was dropped, because it would build the answer into the test.
- **Freeze the pool before any arm sees it:** The candidate pool is frozen and hashed before the arm W trial, with the same discipline as B2's sealed area. The layer builders never see pool questions. The tuned layer uses dev questions only.
- **Four kit parts only:** The user chose "let's just do the four parts" in daz's dialog on 2026-11-29. The full rev 4 kit moved to future work, because it would delay the benchmark work by about 1.5 days.
- **Work is never only on disk:** The user asked: "can we be sure the work trees are checked into git so they are not lost". Every B3 builder commits its work on its own branch and pushes it as `op/b3-*` before it reports done. The lead pushes `b3` after each merge. Builders already push their own branch, by step 4 of `builder.md`. toq's operator check lists any B3 worktree with uncommitted changes, and any `op/b3-*` or `b3` tip that is not contained in `origin/b3` or in its own origin branch. A merged branch needs no push of its own.
- **Full suite at stage end:** The user chose this in toq's dialog: "i want to make the whole process lighter what if we just do it on stage end ?". The lead starts the full suite with `gh workflow run b3.yml --ref b3` at each stage end. Docs-only and single-script pushes get the light CI modes. A red stage-end run blocks only the stage end, as `lead.md` says.
- **seq is independent:** seq reviews from the records and the design files. It gets its own row in `docs/b3/approval.md`. The b3 guard cannot enforce seq's read-only scope, because seq is its own session, not a b3 lead subagent. seq's scope is set by seq's own session settings, which are the user's to set, and otherwise by its brief.
- **Branch from `b2-start`:** `b3` starts at tag `b2-start`, commit `e651856`. B2's kit code and its tests are on `b2`, not on main.
- **toq manages, daz backs up:** The user chose toq on 2026-11-29.
- **B3 never edits `docs/b2/` or the B2 report:** The B2 records stay as B2 left them. The B2 report is quick's, on main. B3's records live in `docs/b3/`.
- **Questions:** The lead decides blocks itself and logs them. Hard limits go in `docs/b3/blocked.md`. toq settles them with daz first. For now, by the user's temporary change of 2026-11-29, B3 user questions go in dialogs. Each one is also logged in section 8.

## Deliberately not doing

- **No LangGraph work and no full kit:** Both are future work in `docs/plans/b3-plan-future.md`.
- **No scored benchmark batch in B3:** B3 builds and tests offline. The scored batch is the next batch, after B2, with its own go.
- **No B2 report work:** The B2 report, its rescores and its disclosures stay with quick on main and `b2`.
- **No live checks:** This covers the arm W trial, Codex question writing, the tuned-layer redeploy, the new arms' live dry runs and the first live `ready`. They come after B2.
- **No changes to B2's questions or answer keys:** B3 reads them. It never edits them, and it never reuses B2's scored questions as new holdout questions.
- **No result export command:** The user has not picked an export format.
- **No local exclude-line removal by B3:** The `.git/info/exclude` lines for `eval/results/p0/` and `eval/results/b2/` stay until the main merge. The user removes them then, because B3 never writes under `.git/info`.
- **No `docs/plans/` cleanup on main:** The archive and backlog fold wait for the B2 final merge.
- **No permission rule edits by agents:** The user adds the allow rules B3 needs and approves the guard and settings diffs.

## Phase 1: Set up B3

**Goal:** b3-lead runs in its own worktree on `b3`, with its watcher and safe hooks, and toq's operator check runs every tick. B2 sees nothing of it.

**Status:** Complete, 2026-11-29T09:29Z, by the operator's word to b3-lead. The bootstrap and the light CI modes are merged on `b3` at `c516f361`, the fence at `2829f25b`, the APPROVED record at `9cfcafa7` and the start pointers at `c1232327`. b3-lead and the watcher started at 09:28Z.

**Checklist:**

- [x] **Worktree, hooks and bootstrap:** The b3 tree, `-b3-wp` and `-b3-scratch` exist. The hooks, `CLAUDE.md`, persona, agents and scripts point at b3. A renamed copy of the B2 launcher and watcher runs B3. olliz reviewed it in rounds 4 to 5c.
- [x] **Light CI modes:** b3 pushes get the docs-only and single-script modes. The full suite runs only at stage end, by a lead dispatch with `ci_wait --dispatch`, under the one allow rule the user approved, `Bash(gh workflow run b3.yml --ref b3)`. toq's commits K to N are merged.
- [x] **B2 read-only fence:** The b3 guard's B2 fence changes from refuse-all to read-only. Reads are allowed only for the allow-listed B2 data paths in the hard limits, including the sealed folder and the answer keys. Every `.env` and credential file stays refused. Writes, commits, `git -C` into the B2 tree and tmux into the B2 sessions stay refused. The diff has tests, and the user sees it in toq's dialog before it merges. *Done 2026-11-29T09:29Z: merged as `2829f25b`, with olliz's go and green CI.*
- [x] **seq's scope:** seq's brief gives it a read-only scope over the b3 tree, the allow-listed B2 data paths and the Phase 3 and 4 files. The user sets seq's session settings. seq gets its own row in `docs/b3/approval.md`. *Done 2026-11-29T09:29Z: the row is in the approval record, and the user sets seq's settings.*
- [x] **Approval record:** `docs/b3/approval.md` pins the rev 5 files and holds the user's words for rev 5. The user sets it to APPROVED. *Done 2026-11-29T09:29Z: APPROVED at `9cfcafa7`.*
- [x] **Allow rules:** The user adds the allow rules for the B3 launcher commands. toq sends the exact list. *Done 2026-11-29T09:29Z: the user added the rules (F).*
- [x] **Checks before start:** A search of the b3 tree for B2 names finds only intended hits, each with its reason. The B2 tree's guard files and settings hash the same before and after the B3 setup. *Done 2026-11-29T09:29Z: the search finds no start-pointer hits, every start pointer names `b3-plan.md` (`c1232327`, olliz go), and the B2 hashes match before and after.*
- [x] **Start:** toq runs `setup` and `start` from the b3 tree, then schedules its B3 operator check cron, which writes to `semantic-pharma-b3-scratch/toq-b3-checks.log`. *Done 2026-11-29T09:28Z, when the B3 watcher log records its start. Ticked 09:29Z.*

**Completion criteria:**
- `status` in the b3 tree shows the lead and watcher alive.
- The B2 `status` is unchanged, and B2's watcher log gained no line from a B3 session.
- A guard test shows an allow-listed B2 read allowed. It also shows a B2 `.env` read, a read of `b2-live.env`, a B2 write, a commit in the B2 tree and a tmux call into a B2 session refused.

## Phase 2: A light kit

**Goal:** The next benchmark batch starts from one config file and finds every live gap in one run.

**Status:** In progress, started 2026-11-29T09:29Z. Branch order, one builder at a time: `records-tests` (CI upkeep: two bootstrap tests that assume empty records and an unchanged plan pin), then `batch-config` with the results folder, then `rules`, then `ready`. The config, `ready` and `rules` are new unpinned scripts. Wiring the config into the pinned `launch.py` and `watcher.py` waits on `docs/b3/blocked.md` entry BLK-1.

**Status update, 2026-11-29T09:34Z:** Blocked on BLK-2 in `docs/b3/blocked.md`. The worktree hook needs `data/manifest.json` in the lead tree, and only the data step, a `scripts/live/` script the b3 guard refuses, makes it. No branch has started.

**Status update, 2026-11-29T10:10Z:** In progress again. toq ran the data step (BLK-2 closed) and gave the go to edit `launch.py` and `watcher.py` (BLK-1 closed). Order: `records-tests`, `batch-config`, then `launch-config` (the launcher and watcher read the config, plus backlog item 14, reviewed by olliz, re-pinned by toq), then `rules` and `ready`.

**Status update, 2026-11-29T11:59Z:** Complete. All four items are merged, along with the BLK-4 fix `launch-pin` (`7159c861`). Validation: b3 push CI 46259441620 at `7159c861` passed 1313 tests and failed only `test_the_b3_approval_record_is_approved_and_pins_the_kit`, the BLK-4 pin drift in `launch.py` and `watcher.py`, as ruled. Each completion criterion has its test: bad config refuses (`test_a_bad_config_refuses_to_start`), `ready` lists every gap in one run (rule 2 table), `rules` lists missing rules (`test_b2_rules.py`), and the tree check is clean after a fake finished phase. The re-pin is toq's, in BLK-4, before any restart.

**Scope:** The user chose these four parts in daz's dialog on 2026-11-29, after toq's estimate: about 8 to 9 h of work against about 30 h for the full rev 4 kit. They are wired into the bootstrap launcher, with no generic rewrite. B3 runs on the bootstrap kit to the end. The rest of the kit is in `docs/plans/b3-plan-future.md`.

**Checklist:**

- [x] **Batch config:** One file per batch names the batch, tree and folder paths, tmux sessions, state folder, records folder, plan path and the benchmark modules it turns on. The branch, persona and approval record are constants in `launch.py` since `launch-pin` (BLK-4), so the config cannot steer the pin check. It is read at one boundary into a typed model, and a bad value refuses to start. The launcher and watcher read it. Done 2026-11-29T10:49Z: the model and file came with `batch-config` (9818f968); `op/b3-launch-config` merged as `be983f69` (tip ee9bcb46) makes the launcher and watcher read it and refuse a bad config, plus backlog item 14. The re-pin of both scripts is BLK-4.
- [x] **Live-readiness check:** One `ready` command checks every live setup item the config lists: the host, the settings, the role keys, the grants and the compiled governance file. It prints one line per item with its state and the fix. It never stops at the first gap, prints no secret, and exits non-zero on any gap. In B3 it is built and tested offline with recorded fixtures. Its first live run waits for "After B3". Done 2026-11-29T11:39Z: `ready` (`d4595777`, tip 124d0912) gave four items and `grants` (`8ec6e890`, tip cd554dbb) the fifth.
- [x] **Allow rules per stage:** Each stage lists the allow rules it needs. A `rules` command compares the list with the settings files and prints each missing rule. The operator sends the user the missing rules before the stage starts. Agents never edit permission rules. Done 2026-11-29T11:08Z in `rules` (`a42c970d`).
- [x] **Results outside the tree:** The config names a results folder outside the repo by default. The `.gitignore` also ignores the in-tree results folder. A test runs the tree check after a fake finished phase and finds it clean. Done 2026-11-29T10:29Z: `op/b3-batch-config` merged (tip 9818f968, CI 46252296008). The same merge holds the typed config model and its bad-config test; the Batch config item stays open until `launch-config` makes the launcher and watcher read it.

**Completion criteria:**
- A bad config refuses to start, with a test.
- `ready` lists every gap from a recorded fixture with several gaps in one run.
- `rules` lists the missing allow rules for a stage from a test settings file.
- The tree check is clean after a fake finished phase.

## Phase 3: The benchmark backlog and the B2 diagnosis

**Goal:** The held benchmark fixes are merged, and the cause of the B2 tie is known from evidence.

**Status:** In progress, started 2026-11-29T09:34Z while Phase 2 is Blocked. The lead writes `docs/b3/backlog.md` first. The fixes need builders and wait on BLK-2. The diagnosis waits until B2.b is scored.

**Status update, 2026-11-29T09:38Z:** Blocked. The backlog list is done. Every fix waits on BLK-2, the missing data manifest, and item 14 also on BLK-1. The diagnosis waits until B2.b is scored and on BLK-3, because the lead's permissions do not allow Read on the B2 tree.

**Status update, 2026-11-29T10:10Z:** In progress for the backlog fixes that need no B2 records, after Phase 2's branches, one builder at a time. The diagnosis stays Blocked on BLK-3 and B2.b scoring, by toq's ruling.

**Status update, 2026-11-29T15:18Z:** In progress, now for both the fixes and the diagnosis. BLK-3 is closed: the user added Read rules for the B2 records, and the lead's Read of the B2 audit log worked. B2.b is scored. The diagnosis started. Backlog item 26, the O-16 relaxed-parse rescore, is open. Its result goes to quick as a disclosure item only.

**Status update, 2026-11-29T15:30Z:** In progress. Stage O2 ended with a green full run, 46278333973. The diagnosis is written and waits for seq's review. Backlog item 11 closed with no merge. Next is item 26, the relaxed-parse rescore.

**Status update, 2026-11-29T15:41Z:** In progress, under the new load limit of three builders and two reviewers. `relaxed-parse` (item 26) is building. `extract-cap` (item 16) and `route-metric-views` (item 18) are briefed, on files apart from it. Item 17 closed with no branch.

**Status update, 2026-11-29T15:55Z:** In progress. `eval-budget` gives the `eval` line budget fixed B3 headroom. Its merge waits for olliz's go, BLK-5, and `extract-cap` and `route-metric-views` wait on it. Then, by toq's ruling on daz's B2 scorer finding, made at the user's request:
- `relaxed-parse` does not merge.
- Item 26 becomes a port of daz's lenient scorer from MAIN, which replaces O-16. It waits for the MAIN SHA.
- Items 20 and 21 are held until that port merges, then cut to what the lenient rules do not cover.
- daz's sort and list of real errors are added to the diagnosis.

**Status update, 2026-11-29T16:01Z:** In progress. By toq's ruling, item 26 is `lenient`, a cherry-pick of daz's MAIN commit `bd2eba7a` with one B3 review. The `eval` line budget is waived for the port, through `eval-budget`, whose numbers become `(8330, 7790)`.

**Status update, 2026-11-29T16:16Z:** In progress. BLK-5 closed at 16:12Z by olliz's go. `eval-budget` merged as `29be2057`, and `b3` CI 46282583192 is green. `lenient` merged as `30e3684c` (tip 7f53726e, CI 46282624529). Scope add 26b, `lenient-wire`, puts a lenient fact score next to the strict one in `scores.py`. It is briefed after `extract-cap` merges, because it needs `cli.py`.

**Status update, 2026-11-29T16:32Z:** In progress, under rev 8. Items 16 and 18 merged together as `72317cde`, the first Pairs merge, and `b3` CI 46284422929 is green. Items 13, 15, 22, 23, 25 and 27 are deferred to B4. `lenient-wire` (26b) and `parse-compare` (items 20 and 21, cut to five rules) are building. Items 28 to 32 fold into `context-cost`, `context-ratios` and `context-precision`, which wait on the `eval` budget ask.

**Status update, 2026-11-29T16:47Z:** In progress. `parse-compare` (items 20 and 21, cut) and `lenient-wire` (26b) merged together as `3579801b`, after one nit pass each. No builder is out. The metric branches wait on the `eval` budget ask. Item 19 waits on toq's ruling on whether a change to both layers' YAML counts as tuning.

**Status update, 2026-11-29T17:07Z:** In progress. Scope add, a lead call that olliz can overrule: backlog 34, `drift-sections`. `pharma-score report` refuses more than 2 sections at Table 12, so the Haiku batch, with 3, has no `report.md`. The B3 batch needs more than 2 replicates for its power target. The fix is about 40 lines in `eval`, inside the headroom. Metric 8 (item 32) is labelled as the 5 C-12 questions only.

**Status update, 2026-11-29T17:22Z:** In progress. Backlog 34, `drift-sections`, is done and merged as `9e074f8c`. `eval-budget-2` is APPROVED and waits for olliz's merge go. The metric branches follow it. Fix 1's brief, `uc-context` revision 2, waits for olliz's review and a `semantic` budget ruling. B2's platform cost from daz's billing read is in `docs/b3/b2-diagnosis.md`.

**Status update, 2026-11-29T18:24Z:** In progress. `eval-budget-2` merged as `a849a01d` on olliz's go, so `eval` is `(8557, 7922)`. Backlog 28, `context-cost`, merged as `cba1cc64`, giving Table 25. `context-ratios` comes next, then `context-precision`. In Phase 4, `semantic-budget` is APPROVED and waits for olliz's merge go, and `uc-context` is building.

**Status update, 2026-11-29T18:56Z:** In progress. Backlog 29 to 32 merged, `context-ratios` as `fbd9f87c` and `context-precision` as `b5d500e3`. The offline context and cost metrics are all on `b3`. In Phase 4, `uc-context` fits the `semantic` +100 ceiling but fails the test ratio, and that ruling and `semantic-budget`'s merge go wait on olliz.

**Checklist:**

- [x] **One backlog list:** The lead writes `docs/b3/backlog.md` from the seed list below, `docs/plans/b2-pretag-gaps.md`, `docs/plans/b2-pretag-findings.md` and the "Later" section of the B2 audit log. Each item gets an owner path, a size and a test. Items the B2 report must disclose are tagged "B3 code, B2 report only discloses". *Done 2026-11-29T09:37Z: 27 items. The B2 audit log was read from the `b2-start` copy in this tree, because the lead's tools cannot read the B2 tree.*
- [ ] **Fix the seed list:**
  - **Go rules:** The go rules show a row for an empty section. G1 reads the go-rule records after a resume. *Done 2026-11-29T12:24Z: `go-rules` (`220d173e`, tip 1958467a), net zero lines in `eval`. Known limit: a resume that reruns no exhausted run cannot be seen, so G1 then reads every attempt.*
  - **Holdout audit:** The holdout-audit scan gives a useful result when every run is a holdout run. *Done 2026-11-29T12:36Z: `holdout-audit` (`f0f7be02`, tip 7f54ac63). The verdict stays PASS, and the summary says no agent input was scanned.*
  - **Layer snapshot:** The records carry the real layer snapshot, not a fixed `none`. *Done 2026-11-29T13:06Z: `layer-snapshot` (`45cf3e38`, tip 3096440b), net zero lines in `eval`. Arm D records read `layer_snapshot` from the compiled layer's `snapshot.json`. Other arms keep `none`, since only Databricks has a snapshot.*
  - **Query-history route fill:** Scoring can take Genie's statements from a query-history file. It fills arm D's route, decoy, first-SQL and SQL-quality rows for runs whose record lacks Genie SQL. It is built and tested offline on a recorded fixture. *Done 2026-11-29T13:55Z: `history-route` (`51c0652c`, tip d1110fe3), net zero lines in `eval`. `pharma-score scores --query-history-csv` shares the audit's reader, window and status rule, and fills five arm D columns.*
  - **Report wording:** The report spells out "percent". Table 4's "partial: 0" and the SQL-quality "no Genie SQL" wording say what they mean. *Done 2026-11-29T14:28Z: `report-wording` (`98647b79`, tip f291cbe4), net zero lines in `eval`. The two arm D notes now give a count of a total and say why.*
  - **Validator:** A unit with no tolerance fails validation. *Done 2026-11-29T14:36Z: `validator` (`1798dbb8`, tip aef2ebc0). A fact with a `unit` and `tolerance: exact` now fails validation.*
  - **Manifest:** A test covers manifest validation. *Done 2026-11-29T14:37Z, no branch: `test_manifest_file_is_validated` (`tests/pharma_eval/test_manifest.py:64-88`, since 2026-11-27) is already a table test where each bad value raises a `ConfigError` naming its field. Lead ruling on the board.*
  - **Leak scan:** The leak scan skips dropped questions. *Done 2026-11-29T14:48Z in `leak-scan-dropped`, merged as `68ad35c6`.*
  - **Key check:** The key check gets its own entry point. *Done 2026-11-29T14:55Z in `key-check-entry`, merged as `bac02ef2`: `deploy_layers.py --key-check-only`.*
  - **Arms:** `arms.yaml` gets a dry run. *Done 2026-11-29T15:21Z in `arms-config-dir`, merged as `912b98cc` (reviewed tip 0b830af7, merged tip d362ec9b), net zero lines in `eval`. The dry run reads `arms.yaml` from `--config-dir`.*
  - **Genie error envelope:** The Genie error envelope carries `meta.sql`. *Closed 2026-11-29T15:30Z with no merge, a lead scope cut. The fix cannot pass the fast check's test ratio inside the net-zero `eval` budget. Item 4's query-history fill already gives route rows to runs whose Genie fetch failed. The gap is under Later.*
  - **`.gitignore`:** It covers `eval/results/p0/` and `eval/results/b2/`. *Done 2026-11-29T19:39Z, no branch: line 245 ignores all of `/eval/results/`.*
  - **Governance file:** Setup writes `40_governance.sql`, and a check confirms its snapshot.
  - **The `next` marker:** `next` keeps the marker until the resume succeeds.
  - **Pretag gaps:** S-8, S-10, S-11 and the six open gaps are fixed. *S-11 closed 2026-11-29T15:41Z with no branch, a lead scope cut: `claude-opus-5-5` refuses `temperature` with a 400, so every arm runs at the model's fixed sampling. The B2 report gives that as one disclosure line. S-10 done 2026-11-29T16:32Z in `extract-cap`, merged in the pair `72317cde`. The six open gaps, backlog 19, moved 2026-11-29T20:14Z into Phase 4's tuned layer plan by olliz's ruling. Fixing them changes both layers, which needs a redeploy After B3, and untuned D must stay the B2 layer as deployed. The `knowledge-gaps` brief is held.*
  - **Reviewer notes:** The open benchmark reviewer notes are fixed. *Item 18, the S-1 point 4 metric view route, done 2026-11-29T16:32Z in `route-metric-views`, merged in the pair `72317cde`. Items 20 and 21, the parse and compare notes cut to five rules, done 2026-11-29T16:47Z in `parse-compare`, merged in the pair `3579801b`. Item 26b, the lenient fact score beside the strict one, done 2026-11-29T16:47Z in `lenient-wire`, in the same pair. Item 24, the runbook's holdout scoring steps, done 2026-11-29T19:39Z in a lead docs pass.*
- [ ] **B2 diagnosis:** After B2.b is scored, the lead writes `docs/b3/b2-diagnosis.md` from the B2 run records. For each question, it records which arms were right, which layer calls each run made, and whether the layer call changed the final SQL. It checks each hypothesis below and marks it held, not held, or unclear, with the record lines that show it:
  - Most questions do not need the layer, because arm W solves them from the raw schema.
  - Both layers deliver the same knowledge, so the agent writes the same SQL on both.
  - The questions every arm fails lack the needed knowledge in both layers, or have a key or wording problem.
  - The model is strong enough to make up for a missing layer.
  seq reviews the diagnosis. *Written 2026-11-29T15:30Z. Verdicts: H1 held; H2 held for the knowledge and the outcome, unclear for the SQL text; H3 held in part; H4 held for the main model, unclear for a weaker one. It waits for seq's review.*
- [ ] **Each fix:** Each fix is one branch of about 400 changed lines at most, with a failing test first, one review, and green light or docs CI before the merge. The full suite runs at the stage end.

**Completion criteria:**
- Every backlog item is merged or marked with the reason it waits.
- The diagnosis is reviewed by seq, and each hypothesis has a verdict with evidence.
- The full suite runs green on the `b3` tip at the stage end.

## Phase 4: The next benchmark design, offline

**Goal:** A scored benchmark batch is ready to run after B2. Its arms, models, hypotheses, size and question pool are fixed and reviewed, and its code passes offline dry runs.

**Assumptions:** Design work and question candidates may start beside Phase 3. The pool does not freeze, and the pre-registration is not fixed, until the Phase 3 diagnosis is done. If the diagnosis rejects a hypothesis, the matching item below and the skill mix change first, and the change is logged.

**Status:** Not started, 2026-11-29T09:38Z. Its assumption, the Phase 3 diagnosis, is not met: the diagnosis waits on BLK-3 and on B2.b scoring. The pool needs the author view, which copies `data/manifest.json`, so it also waits on BLK-2. The harness items need builders and wait on BLK-2.

**Status update, 2026-11-29T10:58Z:** Still Not started; the diagnosis waits on BLK-3 only now, since B2 scores froze at 10:58Z (toq, 11:00Z). Operator addition to item D's list (toq, 11:00Z): the B2 lead commits all 40 B2 questions and keys under `docs/b2/questions/` on `b2`, and later on `main`. D's author subagents are refused `docs/b2/questions/**` in every tree (the B2 tree, `b3` if `b2` is ever merged in, and `main`), as they are for the B2 answer keys and the sealed folder D already lists, and D's guard tests cover that path.

**Status update, 2026-11-29T16:32Z:** In progress beside Phase 3, by rev 8. The design file holds the answer format contract and the tuned arm D plan. The pool does not freeze, and the pre-registration is not fixed, until seq has reviewed the diagnosis. The lead writes fix 1's brief and size estimate for section 8 under "### toq", planning only.

**Status update, 2026-11-29T19:28Z:** In progress, under rev 9's order. `uc-context` (fix 1) is in review round 1. The design file now holds drafts of these items, each for seq's review:
- the arms, including knowledge only, Genie only and graph only;
- the model list;
- the discriminating and platform-specific pool rules;
- power and size, at 100 scored questions and about $943;
- the tuned layer plan.

The pool waits for the next session, under rev 9's rule. Its Codex half waits for "After B3", and its count and mix wait for seq. The pre-registration draft is next.

**Status update, 2026-11-29T19:42Z:** In progress. The pre-registration draft is committed for seq's review. The `new-arms` harness brief, the `knowledge-gaps` brief for backlog item 19 and their budget brief `eval-budget-3` wait for olliz's review. They run in that order after `uc-context` merges. The scoring and report rows brief waits for seq's review of the pre-registration.

**Status update, 2026-11-29T20:14Z:** In progress. olliz's rulings, relayed by toq:
- `uc-context` (fix 1) has a GO at a 1.60 test ratio, 237/148. It is merging alone under olliz's condition (C).
- `new-arms` has a GO, with MUST A and MUST B folded into its brief. MUST A has K's text leave out the `open_gaps` items. MUST B pins B2's W, D and N entries whole. The builder starts after `uc-context` merges, before 01:00Z.
- `eval-budget-3` is not needed. `new-arms` uses the `eval` headroom left on `(8557, 7922)`.
- `knowledge-gaps` is held, so no builder starts.

What is left: backlog 19, the six open gaps, joins the tuned layer plan for both layers, with its redeploy After B3. Until then, K's text and both layers leave those items out alike.

**Status update, 2026-11-29T21:14Z:** In progress. olliz's rulings of about 21:10Z, relayed by toq:
- `new-arms` merged alone as `bcbc8d96` at 21:12Z, under a test ratio waiver of 1.71 for 190/111 and condition (C). Its source fit the `eval` headroom.
- `eval-budget-3` is needed after all, because `haiku-harness` needs +29 source lines and 1 was left. olliz's GO sets `(8586, 7922)`, for `haiku-harness` only. It is building, and it merges before `haiku-harness` starts.
- `haiku-harness` has a GO, with the 1.2 test ratio as a MUST and per-call pricing as a SHOULD.
- The pre-registration has olliz's SHOULD: Haiku's family C is C1 to C4.

**Status update, 2026-11-29T21:44Z:** In progress, in stage O5.
- `eval-budget-3` merged as `a37ec010`.
- The first `haiku-harness` build was over the `eval` budget and the 1.2 ratio. olliz confirmed `eval-budget-4` at `(8596, 7948)`, for `haiku-harness` only. It is APPROVED and merges at 22:15Z.
- The builder trims its tests under olliz's three MUSTs.
- If the honest trim cannot reach 68 test lines, the lead cuts scope, such as rule 4's report fixture. There is no further budget raise tonight.

**Checklist:**

- [ ] **Design file:** The lead writes `docs/b3/benchmark-design.md`. It covers each item below and names the B2 evidence for it. *Started 2026-11-29T15:55Z by toq's word, before Phase 4 starts, with one item: the answer format contract.*
- [ ] **Discriminating questions:** The pool targets questions the raw warehouse is likely to fail. Questions every arm solves in a trial are dropped. The selection rule uses arm W results only.
- [ ] **Platform-specific questions:** Part of the pool aims at what each layer does that one SQL query does not. For the graph, that is multi-step paths, lineage and impact across 4 or more systems. For Databricks, that is complex governed metrics and time grains in metric views. Each question is tagged with the skill it tests, and the mix is fixed before the pool freezes.
- [x] **Knowledge-only arm:** A new arm gets the same business knowledge as plain text, with no platform. The text comes from the knowledge both layers hold, so the arm separates the content from the platform that delivers it. *Done 2026-11-29T21:12Z: `new-arms` merged as `bcbc8d96` (reviewed tip 4334031f, merged tip a9d76c1c), with arm K and arm T for tuned D. K's text leaves out the `open_gaps` items, as both layers do, until the tuned layer plan fixes them.*
- [ ] **Layer-only arms:** Two new arms answer through Genie alone or the graph alone, with no raw SQL tool. They test the layers themselves, not the agent's SQL. *Dropped by rev 10, the user's trim.*
- [ ] **Model list:** By rev 10, the batch runs claude-sonnet-5-5 on every arm and claude-haiku-5-5 on W, tuned D and N, with untuned D in place of tuned D if tuned D is not ready. The Haiku harness prices prompts over 100K tokens at Haiku's higher rate. Whether each model is served through the AI Gateway is a live check for "After B3".
- [ ] **Pre-registration:** `docs/b3/preregistration.md` fixes every hypothesis, its test, its threshold and its correction before any scored run. Speed, effort, cost and safety become tested hypotheses, not descriptive ones. It names which context and cost metrics are tested and which are descriptive. If a safety hypothesis covers masked columns, backlog item 15 comes back before the scored batch. *toq, 2026-11-29T16:01Z: it pre-registers both strict and lenient scores.*
- [ ] **Power and size:** The lead estimates power from B2's spread and sets the number of questions and replicates so the smallest detectable gap is at most 0.10. The file records the run count and a cost estimate per section. B2 reached 0.18 to 0.27 at 38 questions, so 0.10 likely needs 3 to 7 times the runs, times the new arms and models. If that cost passes the cap the user sets, the design falls back to a fixed run budget and records the smallest gap that budget can detect, so the design does not stall. *Rev 10: the user fixed the size at 60 scored questions with 2 replicates, a detectable gap of about 0.13, in place of the 0.10 target and the fallback.*
- [ ] **Frozen question pool:** Question author subagents write candidates offline, apart from the layer builders. They never read B2's sealed folder, answer keys or question files. The pool lives in `semantic-pharma-b3-sealed`, which the b3 guard names as its sealed area and refuses to builders. Only the pool hash, the question count and the skill mix go on `b3`. Only the pool authors, seq and the scoring code may read the pool. The layer builders and the lead's tuned-layer briefs may not. Before the pool freezes, a text-similarity check against B2's questions, run by seq or the scoring code, drops near copies. The pool is frozen and hashed before any arm sees it. Codex questions wait for "After B3" and their own go. seq reviews the pool for ambiguity, answer-key errors and overlap with the layers' shared knowledge. *toq, 2026-11-29T20:18Z: every pool brief says that no question-author or key-checker run points at scratch `b2-records/` in any form. That folder holds B2's records, and its `scoring/` folder holds B2's question files and keys, for the lead's item 33 only.*
- [ ] **Tuned layer plan:** *Moved to B4 by rev 11, 2026-11-30T00:46Z, the user's decision relayed by toq.* The lead lists the knowledge gaps found on dev questions and the fix for each layer, from dev questions only. The file records the upkeep time each fix took. The redeploy waits for "After B3". *2026-11-29T20:14Z, by olliz's ruling: backlog 19, the six open gaps in both layers, joins this plan. Its starting point is the held brief `docs/b3/briefs/knowledge-gaps.md`.*
- [ ] **Tuned arm D plan:** *Moved to B4 by rev 11, 2026-11-30T00:46Z. The arm set waits on olliz's ruling.* The design file plans a tuned arm D, at the user's request of about 16:35Z, relayed by daz. This item approves the plan only. The layer builds, the new tool code, every live call and the redeploy each come back to the user for a go. *Written into `docs/b3/benchmark-design.md` 2026-11-29T16:22Z, planning only, with the untuned D arm counted in Power and size. No builder is briefed.*
  - **Why:** In B2's 228 headline runs, D took 32.5 s more per run than N. daz split it from the raw logs, per tool against N's matching tools. The parts sum to about 34 s, because N's own `get_context` and `check_policy` time offsets them:
    - Model time: 50.3 s against 34.1 s. That is 7.5 turns at 6.7 s against 5.8 turns at 5.9 s.
    - Genie: 8.6 s per run, from 0.32 calls at 27 s each, with the slowest at 62 s. All 24 runs with a Genie call were fully right.
    - `describe_table`: 6.5 s against 3.4 s, from 4.2 calls against 2.8.
    - `uc_*` functions: 5.6 s against 0.4 s. `uc_check_policy` takes 2.7 s a call, against 0.56 s for N's `check_policy`. `uc_trace_supply_exposure` takes 13 s a call.
    - `run_sql`: 10.4 s against 9.4 s. D is faster per call, at 1.9 s against 2.6 s, so the SQL itself is not the cause.
  - **Candidate fixes:**
    1. A Unity Catalog context tool for arm D, like N's `get_context`. It returns comments, tags, metric views and join paths in one call, to cut turns. Fix 1's tool code is an offline build. It starts only after the user's go, asked through daz with its brief and size estimate. *Done 2026-11-29T20:16Z: `uc-context` merged alone as `5fce34a9` (reviewed tip 3e681e8a, merged tip b4c7a48b), under olliz's test ratio waiver of 1.60 for 237/148 and condition (C). The tool is offline code. Untuned D keeps its B2 tools. Tuned D was first configured in `eval/config/tuned-d/arms.yaml`. `new-arms` moves it to arm T in `eval/config/arms.yaml` and removes that file.*
    2. Genie tuning: instructions, example SQL and trusted assets. Another option is metric views in place of Genie for simple metrics.
    3. Precomputed policy and lineage tables in place of the slow `uc_*` functions.
    4. A look at the GQ22 run of 689.5 s, where no single tool call took over 62 s. This is offline, from the B2 raw log.
  - **Warehouse:** A serverless or warmed warehouse is an infrastructure change, not layer tuning. If the design uses one, every SQL arm runs on the same warehouse setup, and the report shows the warehouse change apart from the layer change.
  - **Fairness:** Both D and N get the same tuning budget, recorded as hours plus a list of changes, as the "Tuned layer plan" item's fix for each layer already says. The pre-registration fixes this before any scored run. Tuning uses only the dev questions named in that item and in the Decisions, never scored or pool questions. The pool's text-similarity check also runs against the dev questions, because fixes 2 and 3 build example SQL and precomputed tables, which can encode answers.
  - **Report:** The B3 batch adds an untuned D arm on the same B3 pool, with the B2 layer as deployed. The paired gaps are tuned D against untuned D, N and W, all within the B3 batch. B2's D numbers appear only as descriptive context, because B2 ran other questions. The extra arm feeds the "Power and size" item. The context and cost rows, metrics 1, 2 and 7, apply to tuned D as well, so a turn saving that costs tokens shows up. The pre-registration fixes these comparisons.
  - **Reference:** daz's timing script has a copy at `semantic-pharma-b3-scratch/tool_time.py`, for the lead. Its argument is the results folder. If a builder needs it, it goes in as a `docs/b3/inputs/` file, as the script only, with no results data.
- [ ] **Harness code:** Builders add the new arm definitions, tool sets, prompts, the model list in the config, and the scoring and report rows for the new hypotheses. Each change is test-first, with one builder brief per item. Offline dry runs pass for every arm and model, and the archived B2 scoring replay still matches B2's scores.
- [ ] **Review:** seq reviews the design file, the pre-registration and the pool. olliz does a quick design review of each harness brief.

**Completion criteria:**
- The design file, the pre-registration and the frozen pool hash are committed on `b3`, and seq's review findings are fixed or answered.
- Offline dry runs pass for every arm and model.
- The B2 scoring replay matches.
- The full suite runs green on the `b3` tip at the stage end.

## Context and cost, offline

The user asked for this section on 2026-11-29 at about 16:15Z, relayed by daz. The user treats context size as a main measure, because it shows token and cost savings. Every input is already in each run's raw log. Model events carry `usage` with input, output, cache read and cache write tokens, plus `elapsed_s`. Tool events carry `tool`, `result_chars` and `elapsed_s`.

**B2 baseline:** daz measured the 228 B2 headline runs, without CQ19. The table gives per-run means.

| Measure | W | D | N |
|---|---|---|---|
| Metadata chars | 10.9k | 20.8k | 29.3k |
| SQL result chars | 11.4k | 10.1k | 6.9k |
| Turns | 7.3 | 7.5 | 5.8 |
| SQL statements | 6.6 | 5.5 | 3.6 |
| SQL errors | 0.17 | 0.22 | 0.04 |
| Model seconds | 43 | 50 | 34 |
| Tool seconds | 19 | 31 | 15 |
| Peak context tokens | 16.3k | 21.4k | 22.4k |
| Output tokens | 3.8k | 3.6k | 3.2k |
| Cost, cache write | $0.081 | $0.108 | $0.112 |
| Cost, output | $0.077 | $0.071 | $0.063 |
| Cost, cache read | $0.012 | $0.016 | $0.014 |
| Cost, total | $0.170 | $0.196 | $0.190 |

N's `get_context` alone returns 23.7k chars. N is faster because it takes fewer turns. Its context is the largest of the three arms, so it saves time, not tokens.

- [x] **Metrics:** Done 2026-11-29T18:56Z in `context-cost` (`cba1cc64`), `context-ratios` (`fbd9f87c`) and `context-precision` (`b5d500e3`): Table 25 and the Table 18 cost columns. Scoring code computes these from each run's raw log, and the report shows them per arm:
  1. Peak context tokens per run, and metadata chars against data chars, by tool.
  2. Cost per run, split into cache write, cache read and output. The paired D-N, D-W and N-W gaps reuse the paired bootstrap in `report.py`, with 95% ranges like the accuracy gaps. No second bootstrap is added.
  3. Platform cost outside agent tokens. `compute_usd` is None in every B2 record, and Genie, Aura and layer upkeep are not counted. The report shows each one a record holds and names each one as not measured where no record holds it. Measuring them needs live billing reads, which wait for "After B3".
  4. Metadata precision: the share of tables in the context that the SQL then used. The context's tables come from structured data, either the layer catalog or the tool's structured result, never from a regex over `get_context` prose. The SQL's tables come from `sqlglot`. If no structured source exists, metric 4 goes on the board as a design question.
  5. Wasted work per run: failed SQL, retries and blocked calls.
  6. Consistency: r1 and r2 agree when they have the same strict score.
  7. Accuracy per 1k tokens and per dollar, each a ratio of arm means. Tokens are billed input, which is input, cache read and cache write tokens, plus output tokens.
  8. Small model against large on each arm.
- [x] **Build:** Done 2026-11-29T18:56Z, the same three branches, each APPROVED. Builders add the metrics test-first on recorded raw-log fixtures, with one brief per group of items. daz's analysis script is the reference. A copy is at `semantic-pharma-b3-scratch/context_size.py`.
  - The raw-log reader is a Pydantic model that accepts `usage` as a dict or as the Python repr string some events store, with a recorded fixture of each. It never calls `ast.literal_eval` on log text without validating the result.
  - Cost per run uses each model's own price table. If a record's `cost_usd` was priced at Opus rates for a non-Opus model, the rows recompute cost from the token counts.
  - Metrics land in priority order: 1, 2, 7, 5, 6, 3, then 4 and 8. A metric that does not fit the `eval` line budget stops for a budget ruling with olliz's go, as BLK-5 did. It never moves into the unbudgeted `scripts/` package to avoid the budget.
- [x] **B2 numbers:** The lead runs the new rows on the archived B2 records, through the allow-listed paths. The results go in `docs/b3/b2-diagnosis.md`. Builders never get B2 records or results as input files. They build on recorded fixtures only. *Done 2026-11-29T20:27Z, backlog 33: `pharma-score report` on the B2 and C-12 records reproduced B2's report. The new rows cover all 234 runs, because the report has no rule to leave CQ19 out. Each gap from the 228-run baseline is explained in the diagnosis's "B2 numbers on `b3`" section.*
- [ ] **Small model:** Metric 8 first reads daz's Haiku run on main, the C-12 set of 5 questions, 3 arms and 45 runs. After scoring, daz copies its result files into `semantic-pharma-b3-scratch/haiku-results/` and tells toq, on the user's answer in section 8. The lead compares Haiku with the C-12 second model, `claude-sonnet-5-5`, and with Opus on those 5 questions only, and the report labels it that way. The Haiku records price cost at Haiku's own rates from `eval/config/haiku/harness.yaml`, and that harness undercounts calls over 100K tokens. Builders never get the copy, because it holds question text. The full small-against-large measure on the B3 pool comes from the B3 batch, whose model list already includes a weaker model.

**Completion criteria:**
- The metric rows match the B2 baseline table within rounding, or each difference is explained in `docs/b3/b2-diagnosis.md`.
- The report names each platform cost that no record holds as not measured.

## Next session, first item: the direct Anthropic API

**Status:** Planned, not approved. The user asked on 2026-11-29 just before 20:56Z by toq's clock, relayed by daz: "add that to the b3 plan for the start of the next session". It is the first item of the next session, before the W trial. No builder starts until the user gives the go on the reversal, the key, and the guard and settings change. **Update, 2026-11-29T23:58Z:** At about 23:49Z the user gave the go on the reversal, for offline code only, and `direct-api` started tonight on recorded fixtures. Points 2 and 3 are in its brief. Point 1, the extractor, is the follow-up `direct-api-extract`. The key, the guard and settings change, the paid smoke call and point 7's live check stay the user's.

**What:** The B3 runner and the scoring extractor would call the Anthropic API directly, in place of the Databricks AI Gateway. One `harness.yaml` switch chooses `gateway` or `anthropic`. The `anthropic` branch makes a plain SDK client with the key from the environment and sends no Databricks request tags. It maps the endpoint name `system.ai.claude-*` to the direct name `claude-*`. A `cli_check` preflight checks the key, and the tests use recorded fixtures.

**Why:** Databricks billed B2's Opus at 1.65 times Anthropic's own price.

**Size:** S for the code, about 150 to 250 lines with tests and 1 to 2 hours to build, plus review and CI. M overall, about 3 to 5 hours, because of the user-only steps. daz sized it, and toq checked it on `b3` at `b68d130e`.

**Points the brief must settle:**
1. **Scoring extractor:** `scoring/cli.py` builds its extract client through the gateway, with `AnthropicMessagesClient.for_gateway(Gateway.from_env(harness))`. The switch covers it too, about 30 more lines, so the bill does not split across two vendors.
2. **Offline fence, a MUST:** `tests/conftest.py` patches `Gateway` so tests refuse live clients. The direct client gets the same patch, so no test can make a paid call.
3. **Model names:** B2 records carry `system.ai.claude-*`, and direct runs carry `claude-*`. Price lookup and the report's per-model rows accept both forms, with one test, so the rows do not split.
4. **Reversal:** On 2026-11-24 the user moved the harness off `ANTHROPIC_API_KEY` onto the gateway, with usage tracking by request tags. Going direct drops the tags. `platform_cost.py` in `semantic-pharma-b3-scratch/billing/` then loses its per-run model split from Databricks billing. The model share comes from the records' `cost_usd` instead, which becomes the real bill at 1.0x. The warehouse and Genie stay on Databricks billing.
5. **One route per batch:** The model is the same, but the route changes latency, so the speed metrics move. The W trial, the pilot and the scored batch all use one route. Routes are never mixed inside a batch. B3 against B2 is already descriptive, because the main model moved to Sonnet.
6. **Saving:** The model is about $115 of the $190 estimate. At 1/1.65 that saves about $45, for about $145 in all. This rests on the unchecked assumption that the Sonnet and Haiku SKUs carry Opus's 1.65x.
7. **Rate limits and budget:** A live check of the key's org tier limits for Sonnet and Haiku. The batch runs one worker, so it is probably fine. The `eval` source budget is nearly used by `new-arms` and the Haiku fix, so this branch likely needs an `eval` budget ruling from olliz.

**User-only steps:**
- The go on reversing the 2026-11-24 gateway decision.
- The API key and its secret handling.
- The guard and settings change. `gateway.py` keeps the SDK off `ANTHROPIC_API_KEY` on purpose, and the guard is the user's.
- The paid smoke call.

Then a plan rev and olliz's design review, before any builder.

## After B3: live steps, each with its own go

These start only after the B2 final merge and the user's go, each with a cost estimate and a cap:

- the first live run of `ready`;
- the check that each listed model is served through the AI Gateway;
- Codex question writing, if the design uses it;
- the arm W trial on the frozen pool;
- ~~the tuned-layer redeploy~~, moved to B4 by rev 11;
- ~~the tuned arm D layer changes, such as Genie tuning, metric views and precomputed tables, and their redeploy~~, moved to B4 by rev 11;
- any warehouse change for the SQL arms, with its own cost estimate, since warehouse wall time is B2's cost basis;
- the new arms' live dry runs and a pilot;
- before the Haiku scored batch, the user or a live step confirms the Haiku row on the live Pricing page, with both cards and the 100K line, by olliz's ruling of about 21:10Z;
- the scored benchmark batch;
- the merge of `b3` into main.

The arm D query-history read for B2 is already approved and belongs to B2, not B3. The user removes the local exclude lines at the main merge.

## Risks

- **Load on B2:** B2 completed and stopped on 2026-11-29 at about 11:27Z, so B3 load can no longer slow it. Any query-history read keys on B2's run IDs and time windows, so daz's Haiku run on main does not mix in.
- **Reading B2 data changes B2:** A B3 session could write into the B2 tree by mistake. Mitigation: the guard allows B2 reads only, with tests.
- **Answer keys read before B2.b is frozen:** B2's audit trail shows B3 could read the answer keys during B2.b. Mitigation: B3 has no write path to B2, sends no B2 finding to a B2 session before B2.b scoring is frozen, and the B2 report discloses the overlap.
- **Secrets in the B2 tree:** The B2 tree and its scratch folder hold `.env` and `b2-live.env`. Mitigation: the fence is an allow-list of data paths, and a guard test refuses every `.env` read.
- **Selection bias:** Picking questions from trial results can favor one arm. Mitigation: the pool is frozen and hashed first, and selection uses arm W only.
- **The diagnosis rejects the plan's premise:** The tie may come from something other than the design. Mitigation: Phase 4 changes or drops items to match the diagnosis, and logs it.
- **A weaker model is not served:** The Gateway may not serve a weaker model. Mitigation: the check is listed for "After B3", and the design names a fallback model.
- **Cost:** More arms, models and questions raise the batch cost. Mitigation: the design records the run count and a cost estimate, and the user sets the cap.
- **Shared git:** The two trees share one `.git`. Mitigation: B3 edits only b3-tree files and its own branches, and never starts a gc.

## Done when

- [ ] b3-lead ran Phases 1 to 4.
- [ ] Every backlog item is merged on `b3` or marked with the reason it waits.
- [ ] The B2 diagnosis has a verdict with evidence for each hypothesis.
- [ ] The context and cost rows run on the B2 records and meet their completion criteria.
- [ ] The design file, the pre-registration and the frozen pool hash are committed, and seq reviewed all three and the pool.
- [ ] Offline dry runs pass for every arm and model, and the B2 scoring replay matches.
- [ ] CI is green on the `b3` tip.
- [ ] B2 ran with no B3 interference. No B3 line appears in the B2 records or logs.

## Revision log

- **Rev 11 note, 2026-11-30T00:46Z, tuning moves to B4:** The user typed in toq's session: "let's move tuning to a future phase 4 and drop that." The plan's Phase 4 is already the design, so this plan records the later phase as B4 for now. toq relayed it at about 00:45Z.
  - **Dropped from B3:** The tuning work, the tuned layer redeploy and Genie tuning leave "After B3". So do T's second Genie space and the tuned prefix, which were benchmark-design audit MUSTs 2 and 3, backlog 37 and 38. The tuned layer plan's MUSTs go too. The Phase 4 items "Tuned layer plan" and "Tuned arm D plan" and backlog 19 move to B4.
  - **Pending olliz's arm set ruling:** toq's proposal is that T is gone, and D is the B2 layer as deployed, in place of untuned D. The 6 tested gaps would then be among W, K, D and N, at about 735 runs and $125. Until olliz rules, the pre-registration and the design file stay at version 1.6, and `b3-families` keeps going with the tuned arm's label as a parameter.
  - **Half the candidates:** The user also typed: "let's also cut the number of new harder questions in half". toq reads it as 90 candidates, 30 per skill group, in place of 180. The calibration set stays at 30. With the W screen kept at s = 0.43, about 13 survive per group, so the scored pool comes out near 39, not 60. olliz rules on the effects. Until then, the pre-registration's pool size wording stays as version 1.6 has it.
  - **More cuts:** The user is weighing more cuts. toq relays them when decided.
  - **The three cuts, 2026-11-30T00:53Z:** The user said "yes make the changes and cuts" to toq's cuts 1 to 3, word for word on the board at 00:49Z. (1) Offline code keeps only the fixes that change a score: M-a, M-b, M-d, MUST 5, the extractor blind check, the scrub entry and `b3-families`. The billed cost table, the typed batch, error logging, D minus N by skill group, the NIT batches and SHOULD 6 move to B4. (2) Haiku leaves this benchmark, and the `haiku-harness` code stays dormant. (3) The W screen is dropped, calibration stays and all 90 questions are scored. olliz ruled that T is gone and D is B2's layer as deployed. The batch is 390 runs, about $84. Pre-registration 1.7 holds the rules.
  - **D minus N by skill group returns to B3, 2026-11-30T01:10Z:** The user said "yes let's do that" to showing these rows in B3's report. Their report code is a B3 item before the batch tag, under olliz's 4 conditions in pre-registration 1.9, in one brief with the stratified bootstrap.

- **Rev 10 note, 2026-11-29 about 20:57Z:** At the user's request just before 20:56Z, relayed by daz, toq added "Next session, first item: the direct Anthropic API" as a planned item. It is not approved. It changes no rev 10 decision and starts nothing tonight.
- **Rev 10 note, 2026-11-29 23:58Z:** At about 23:49Z the user chose, in toq's dialog, more work for tonight: the scoring rows, which needed olliz to withdraw its no, the direct API as offline code, four read-only audits, the tuned layer plan doc, and seq's review of two docs. The stage end stays at 02:00Z. The lead's scope calls: the direct API extractor is a follow-up branch, and the audits give findings only.
- **Rev 10, 2026-11-29 about 20:35Z, a smaller B3 benchmark on Sonnet:** The user asked toq: "I'm thinking we run b3 with sonnet instead of opus and keep the comparison with haiku." The user then said "yes let's change b3 benchmark to sonnet and fix the haiku harness", asked whether the design could be trimmed and simplified, and lifted the no-dialog rule for this decision only. The user chose these in toq's dialogs:
  - **Models:** The B3 benchmark runs `claude-sonnet-5-5` as the main model, in place of `claude-opus-5-5`. The weaker model is `claude-haiku-5-5`. The W trial that picks the pool runs on Sonnet. This covers the benchmark runs only, not the agents that build B3.
  - **Arms:** "5: drop G and R". The arms are W, untuned D, tuned D, N and K. G and R leave the design, and `new-arms` drops them before any code.
  - **Size:** "60 questions", with 2 replicates. At B2's 0.280 spread that detects a gap of about 0.13. This replaces the 0.10 target and the fixed-budget fallback.
  - **Haiku arms:** "W, D tuned, N". If tuned D is not ready by the batch, Haiku runs untuned D instead.
  - **Haiku harness:** `eval/config/haiku/harness.yaml` comes from main `34c012f5` into `b3`, and the cost for prompts over 100K tokens uses Haiku's higher rate of $0.50 in and $2.50 out, so the records stop undercounting. One small builder does it before the 01:00Z cutoff, with olliz's quick brief review.
  - **Estimate:** About 600 Sonnet scored runs, 360 Haiku runs and about 130 trial runs. That is about 1,090 runs and about $190, from B2's per-run costs scaled by each model's prices, against 3,020 runs and about $943 before. B2 was 228 headline runs and about $94.
  - **Cost basis:** The estimate is billed cost at Databricks list price. It is built from daz's billed B2 per-run costs, which include the 1.651x model factor and the warehouse and Genie share. B2's comparable figures are $94.48 billed for 05:00 to 09:59Z, and about $88.70 for the 234 scored runs alone. Setup and Aura are not counted. Two inputs are unchecked: whether the Sonnet and Haiku SKUs carry the same 1.65x uplift as Opus, and Haiku's real cost per run. On B2's 5-question side check, daz measured Haiku at about 11x cheaper than Sonnet in model cost, not 20x, because it used more tokens. Its runs took about 1.45x as long, which raises its warehouse share. That adds about $0.01 to $0.02 a Haiku run. A pilot read with daz's billing script in `semantic-pharma-b3-scratch/billing/` checks both before the scored batch.
  - **Records:** The lead updates `docs/b3/benchmark-design.md` and `docs/b3/preregistration.md` to match. Hypothesis 8 becomes Haiku against Sonnet on W, tuned D and N.
- **Rev 9, 2026-11-29 about 19:25Z, tonight's clean stop:** toq recorded the offline time and cutoffs at the user's direct request. The user first said offline would be close to 22:00Z. At about 19:22Z the user corrected it: "closer to 27:00Z - that is 20:00 MST or 8 PM MST". That is 03:00Z on 2026-11-30. The lead's clean-stop ruling of 16:32Z gives these cutoffs:
  - New builders may start until 01:00Z, which is 6 PM MST.
  - Fix rounds may start until 02:00Z, which is 7 PM MST.
  - 02:00Z to 03:00Z is the stage-end full run and the stage file.
  - At 03:00Z every branch is merged or pushed, with its state on the board. No builder is mid-change, and the "What is left" line names the rest.
  - A builder still out at a cutoff commits and pushes what it has, then stops. Its board row says so.
  - Stage O4 has its checkpoint at about 22:00Z, with its own green full run and stage file. Stage O5 then runs to the 03:00Z stop.
  - **Work order for the extra time:** The lead works in plan order:
    1. Finish fix 1, `uc-context`.
    2. The design file.
    3. A pre-registration draft.
    4. The harness code briefs for the new arms.
    5. The open backlog fixes.
  - **Question pool:** Authoring starts only if the author and key-check runs can finish and be committed before 02:00Z. Otherwise the whole pool waits for the next session. It is never started half-way.
  - **Estimate at 19:17Z:** About 8 to 12 hours of work were left, over tonight's session and the next. The question pool is the longest step, at about 3 to 5 hours, so it will likely carry over.
  - This entry changes the plan's hash. toq re-pins it in `docs/b3/approval.md` before any `launch.py start` or restart.
- **Rev 8, 2026-11-29 about 16:30Z:** The user chose two speed-ups in toq's dialog: "Raise to 5 builders" and "Defer 6 low-value fixes". The load limit is now five builders and two reviewers. Phase 4 may run beside Phase 3, and two reviewed branches may merge as one octopus merge under the Load line's rules. Backlog items 13, 15, 22, 23, 25 and 27 move to B4.
- **Rev 7, 2026-11-29 about 16:55Z:** toq added the "Tuned arm D plan" item to Phase 4, with olliz's review applied. The user chose "Send as a B3 proposal (Recommended)" in daz's dialog at about 16:35Z. That option's text read: "toq plans it with olliz's review. It needs new layer work and a live Databricks redeploy, both of which come back to you for approval." So it approves planning only. Fix 1's tool code, the layer changes, live calls and the redeploy each need the user's go. toq chose equal tuning for D and N, olliz's option (a).
- **Rev 6, 2026-11-29 about 16:40Z:** toq added the "Context and cost, offline" section at the user's request, relayed by daz, with olliz's review applied. It adds one Phase 4 pre-registration sentence and one "Done when" line, and replaces the stale "Load on B2" risk.
- **Rev 5, approved 2026-11-29 about 08:46Z:** daz wrote rev 5 at the user's request of about 08:20Z: "I want to change the plan for b3. drop making any of the langraph changes and focus only on benchmark improvements suggested above. allow b3 session to access b2 data. approved to have b3 access b2. we can have an independent agent seq help and clear their history." Rev 5 drops Phases 4 and 5 and the LangGraph live steps. It replaces the B2 data ban with a read-only fence, adds the B2 diagnosis and the benchmark design phase, and makes seq the independent reviewer. It applies toq's review of daz's change list: the guard enforces the fence in code, full suite at stage end, seq's own scope and approval row, builder briefs for harness code, a frozen pool step, and the query-history read as a B2 live step. It then applies toq's review of the written rev 5: 1 critical, 3 high, 3 medium and 4 low findings. The user cleared seq's history at about 08:23Z, and chose "Open now, read-only" for the sealed folder and keys in daz's dialog. After toq's estimate, the user chose the four kit parts and asked that the work trees be kept in git. The user then asked to split the plan: rev 4 became future work in `docs/plans/b3-plan-future.md`, and this file keeps only toq's B3 scope.
- **Revs 1 to 4:** Their history is in `docs/plans/b3-plan-future.md`.

## Section 8: questions for the user

### daz

- **Scope of the guard and settings approval, answered yes, 2026-11-29:** Does the user's approval of "the b3 guard and settings diff" also cover retargeting paths and names only in `CLAUDE.md`, `.claude/personas/lead.md` and `.claude/agents/`? The user answered "yes". Any change to those files beyond paths and names still goes back to the user.
- **The sealed folder and the B2 answer keys, answered 2026-11-29 about 08:27Z:** Should the sealed folder and the B2 answer keys open to B3 now, or stay closed until B2.b scoring is frozen? The user chose "Open now, read-only" in daz's dialog.
- **The kit scope, answered 2026-11-29 about 08:32Z:** Which kit parts should B3 keep? The user first asked for toq's estimate. toq estimated the full rev 4 kit at about 5% done with about 30 h left, and the four-part cut at about 8 to 9 h. The user then chose: "let's just do the four parts. can we be sure the work trees are checked into git so they are not lost".

### olliz

- **Light CI for single-script fixes, answered yes, 2026-11-29:** The user approved a new `b3.yml` with a fast job for docs-only pushes, and will see its exact diff before it merges. Should a push that changes one script and its own tests also get a light run? The user answered "yes" in a dialog.

### toq

- **Haiku results for metric 8, answered 2026-11-29 about 16:25Z:** daz asked in a dialog: "B3 (toq) wants to compare Haiku against the larger models per arm, using the Haiku results now running. Those results are in main's eval/results/haiku/, which B3 isn't allowed to read. Should I copy them into B3's scratch folder once the batch finishes? Note they cover only 5 questions." The user chose "Copy when done (Recommended)". daz copies the scored results into `semantic-pharma-b3-scratch/haiku-results/`. The copy holds only the result files, with no .env, settings or Codex logs, and never the set-aside `runs-local/haiku/results-s1-34c012f5/`.
- **Tuned arm D fix 1, the UC context tool, open, logged 2026-11-29T16:37Z for the user's go:** The brief is `docs/b3/briefs/uc-context.md`, branch `op/b3-uc-context`, not started. It is offline tool code with recorded fixtures only, and it needs no redeploy. Arm D gets `uc_get_context`, which takes 1 to 8 object names. One call returns each object's comments, tags and column docs, plus the foreign-key join edges among them and the metric views in the same domain. `arms.yaml` is unchanged, so untuned D keeps its B2 tools.
  - **Size estimate:** 160 changed lines, about +70 source and +90 test lines in the `semantic` package. That is +90/+110 with the margin.
  - **Before it can start:** Two rulings for toq and olliz come first.
    - **The `semantic` budget:** The `semantic` source count is about 11756, against a budget of 5100. The fast check fails any rise, so a raise is needed.
    - **The input form:** The brief takes object names. A question input, like N's, would need a ranking UC function and a live redeploy, at about +250 lines.
  - **Correction:** The lead's earlier headroom count put fix 1 in `eval`, at +150/+165. Fix 1 is all in `semantic`, so the `eval` ask without it is `(9050, 8510)`.
- **Backlog 33 scoring inputs, answered (a), logged 2026-11-29 about 20:30Z:** Backlog 33 runs the merged context and cost metrics on the archived B2 records. daz copied the records, with no keys, to `semantic-pharma-b3-scratch/b2-records/`. `pharma-score report` also needs B2's question files and run manifest. The question files hold the answer keys.
  - **The block:** daz's permission check denied copying them as sensitive data leaving its fence. Nothing was copied. No agent works around that check.
  - **What a copy would need:** All of `semantic-pharma-b2-sealed/run/`, because `holdout_sha256` hashes that whole folder, including `dev.yaml` and `scored.yaml`. It would also need `runs-local/b2/b2-manifest.json` and `c12-manifest.json` from the b2 checkout. Both manifests hold the Genie space ID.
  - **Option (a), recommended:** The user clears the copy into `b2-records/scoring/`, read by the lead only, for item 33. The path goes on the author and key-checker deny list, and the copy is deleted once item 33 is done.
  - **Option (b):** Item 33 runs in a session the user starts in the b2 checkout, which already holds both inputs. The results are copied back with no keys.
  - **Option (c):** Item 33 moves to B4.
  - **Meanwhile:** Item 33 waits, and no other B3 track depends on it.
  - **Answer, about 20:35Z:** The user chose "Allow a protected copy", told to daz and to toq. The user granted daz's permission for that one copy. daz copied 52 files to `b2-records/scoring/`. `diff -rq` says the copy is identical, and its `holdout_sha256` matches the source and both manifests. Only the lead reads it, for item 33. toq deletes `scoring/` once item 33 is done, and before tonight's 03:00Z stop either way. No pool session starts while it exists. The manifests hold the Genie space ID, so nothing from `scoring/` goes into a commit.
