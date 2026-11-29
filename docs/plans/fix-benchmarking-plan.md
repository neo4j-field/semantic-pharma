# Fix the benchmark: B2 implementation plan

**Status:** 2026-11-29T11:23:25Z. Phase 8 is Complete, so every phase is Complete. The hand-off is `docs/b2/handoff.md`. The lead and the watcher stop on daz's go. Before this, at 11:20:28Z: Phase 8 is In progress. C-13, the write-up, and C-14, the hand-off, are done. The stop of the lead and the watcher waits for daz's go. Before this, at 11:07:47Z: Phase 8 is In progress. The B2 scores are frozen at 10:58:03Z by daz's ruling, and R10 is done: the hashed question and key folder is at `docs/b2/questions/` in b2 commit 3ba062fc52b6827f097caa7011c3fdbf73046cb5, and it hashes to the manifest's `7e9cf917…a87`. C-13, the write-up, is next. Before this, at 10:56:01Z: Phase 7 is Complete: B2.a, B2.b and C-12 are done and scored, with no cap passed, and table 18 is filled. Phase 8 is In progress: C-13, the write-up, then C-14, the hand-off. Before this, at 10:12:32Z: Phase 7 is In progress. C-11 B2.b is done: 117 of 117 ok at $21.68 of $60, and go rules G1, G2, G3 and G6 pass for `b2 b2a` and `b2 b2b`. C-12, the second model, is next. The arm D query-history read waits on daz's export. Before this, at 07:53:43Z: Phase 7 is In progress. C-10 B2.a is done: 117 of 117 ok at $21.95 of $60, and go rules G1, G2, G3 and G6 pass for `b2 b2a`. C-11 B2.b is running on daz's 07:58Z go: 117 runs, one worker, $60 cap. Before this, at 05:27:01Z: Phase 7 is In progress. BLK-32 is Resolved by daz's local exclude, and C-10 B2.a is running: 117 runs, one worker, $60 cap. Before this, at 05:20:49Z: Phase 7 is Blocked on BLK-32 in `docs/b2/blocked.md`. The C-10 B2.a run exited 2 at start, because the untracked P0 results trip the manifest tree check, and it spent $0. The fix waits on the operator. Before this, at 05:18:47Z: Phase 7 is In progress on daz's 05:18Z go. C-10 B2.a is running: 117 runs, one worker, $60 cap. CQ19 leaves the headline under the pre-registration at 5663382. Before this, at 05:05:14Z: Phase 6 is Complete: P0 passes go rules G1 to G4 and G6, with 24 of 24 runs ok at $4.57 of $25. Phase 7 is held under daz's 05:05Z ruling. B2.a starts only on daz's go, after toq's review of P0 and of `b2-start` and a sealed review of the scored questions. Before this, at 04:33:58Z: Phase 6 is In progress. C-8 is done: `b2-start` is on b2 e651856, on the user's go relayed by daz, and `runs-local/b2/b2-manifest.json` pins it with holdout hash `7e9cf917…a87`. C-9 P0 is running, 24 runs on one worker with a $25 cap. Before this, at 04:03:32Z: Phase 6 is In progress. `s-schemas-hash` (S-7, schemas hash part) merged at b2 dc9b6d9, so every S branch is on b2. The second reseal passed seq's check at hash `7e9cf917…a87`. The C-8 tag stays on hold until daz clears the pre-tag gate. That gate still needs toq's review of `s-schemas-hash`, daz's ruling on the 7 unparsed pilot facts, the scale-word reports and the G5 leak scan. Before this, at 03:10:55Z: `s-section-scope` (S-2 to S-5 and S-9) merged at b2 27d1e42, and `s-schemas-hash` is building. The C-8 tag stays on hold until daz clears the pre-tag gate. Before this, at 03:03:39Z: `s-score-normalize` (S-1) merged at b2 bd3dc0c. `s-section-scope` is in review, and `s-schemas-hash` starts after it merges. The C-8 tag stays on hold until daz clears the pre-tag gate. Before this, at 02:20:43Z: `s-prompt-shape` (S-6) merged at b2 c2002ff. `s-score-normalize` and `s-section-scope` are building, and the C-8 tag stays on hold. Before this, at 02:11:27Z: The pre-tag fix round's question list is done. Its one live run passed: all four deploy calls passed, and the key check gave 45 of 47, with only CQ18 and GQ20 failing on POL-IC-03. The reseal holds 39 scored and 8 dev questions, with CQ04 dropped. The new holdout hash is in the audit log. The three S branches are building. Before this, at 02:07:36Z: `r-report-tables` merged at b2 38970ba, so B-9 is done. The pre-tag fix round's one live run, `deploy_layers.py`, is running under daz's 01:57Z ruling, and the reseal follows it. The S branches for the setup items are open or queued. The C-8 tag stays on hold until daz clears the pre-tag gate. Before this, at 01:33:49Z: Phase 6 is In progress. Under daz's 01:33Z ruling, the C-8 tag request is on hold until daz says the pre-tag review gate is clear. That review is `docs/plans/b2-pretag-review.md` on `main`. `r-report-tables` and the G5 scan prep go on. Before this, at 01:16:48Z: The O-25 draw and gateway check are done, and O-25 is closed. `r-extract-sample` and `r-plan-harness` have merged. C-8 waits for tables 15 and 18 and the C-12 plan file in `r-report-tables`. The P0 and B2 plan file merged at 01:29:38Z with `r-run-sections`. Before this, at 00:47:41Z, C-7 was done: the deploy passed, 46 of 48 key checks pass, CQ18 and GQ20 stay under BLK-26 (ii), and no question is dropped. Before this, at 00:33:24Z, C-7, the final deploy and live key check, started through `scripts/live/deploy_layers.py`. Report tables 15 and 18, O-24 and O-25 are due before the C-8 tag. Before this, at 00:31:55Z, Phase 5 was Complete. C-5 sealed the 40 scored questions after the pilot revision batch, and the seal hash is in the audit log. Phase 6 is next. Before this, at 00:23:38Z, C-4 was done. The pilot was scored, the go rules pass, and only P3 fires, so no track stops. BLK-26 is closed. The pilot revision batch is running: the Claude author on CQ02, CQ12 and CQ21, and Codex revision run 4 on GQ19. C-5 seals when it ends. Before this, at 00:16:34Z, the 24 pilot runs ended, all ok, at $5.02 of the $15 cap, and `r-go-rules` merged at b2 769d230. Before this, at 23:43:11Z, the C-4 dev pilot run started, with a $15 cap. BLK-31 closed at 23:43:11Z after the operator compiled the deployed layer. The first run attempt, at 23:39Z, spent $0. BLK-30 closed at 23:37:55Z after the operator granted the role groups CAN_USE on the bench warehouse. The BLK-26 ic_goal check passed at 23:38Z. BLK-29 closed at 23:33:04Z when the user added the eight role keys. B-10's run-script row and its Tests row merged in O7, and `r-go-rules` (B-9 go rules) is in review. Before this: at 22:14:39Z the C-4 pilot run was Blocked on BLK-29: the live env had no role principal credentials, so the BLK-26 ic_goal check and the pilot could not sign in. The fixed live script `scripts/live/bench.py` merged at 22:14:39Z, and BLK-28 is closed. At 21:55:50Z the operator ruled BLK-28 (a) plus (3), and `DATABRICKS_HOST` was set. `r-pilot-inputs` merged at b2 6fa892b, and the question set script wrote dev 8, scored 40 and 48 schema files. At 21:52:56Z the pilot was Blocked on BLK-28. At 21:25:54Z: Phase 4 is Complete under the operator's C-3 ruling, and Phase 5 is In progress. The deploy counts as done, and BLK-21, BLK-23, BLK-24 and BLK-25 are closed. The key check fails are sorted. Seven Fabric-only questions get a case fix with their keys unchanged, through the Claude author and Codex revision run 2. The two ic_goal mismatches are a data issue on BLK-26, and slow dev question CQ21 is BLK-27. No question has been dropped. C-4, the dev pilot, starts now with its plan file on Track R. Before this ruling: at 20:49:07Z C-3 was Blocked on BLK-25. The third deploy attempt passed all four calls, and the Genie space was updated under its own title. Then the live key check could not start, because `FABRIC_LAKEHOUSE_NAME` is not set in the live env. C-4 onward wait on the operator. At 20:38:40Z the operator's BLK-24 fix (c) merged as `x-genie-keep-title`. `r-report-tail` (B-9 tables 17 and 24) is building. Earlier, C-3 was Blocked on BLK-24. The deploy's second and last attempt passed build, metadata and domains, then the Genie space update failed with AlreadyExists on the workspace node of the default title. The live key check did not run, and C-4 onward wait on the operator. Tracks R and X go on offline. At 20:09:33Z `x-deploy-no-pages` merged. The live deploy now runs B1's four calls with no pages, and the merge also carries the stage O5 mypy fix. Its review confirmed that steps 0 to 307 are safe to rerun. It also confirmed that no knowledge reaches arm D only through the pages, so B-8 needs no design line. The deploy reruns as its second and last attempt once this b2 tip is green. `l-gaps-both-d` merged at b2 7d58388, so no one-sided gap is left in the parity test. The C-3 deploy is Blocked on BLK-23: it ran 308 of 360 steps, then the knowledge pages POST failed because the feature is not enabled for the account. The Genie space and the live key check did not run. The operator ruled option (b): the knowledge pages stay out of the live deploy, as in B1. `x-deploy-no-pages` has merged, and the deploy reruns as its last attempt. The C-3 reload passed after the operator's OpenSSL fix, and BLK-20 is closed. Its verify ran 337 checks with 0 failed. The C-3 Aura reset passed its second attempt after `x-aura-certifi` merged at b2 fbc0fbc, and BLK-18 is closed. The earlier deploy refusal for a missing `PAGE_OWNER_ID`, BLK-21, is fixed: the operator set `PHARMA_PAGE_OWNER_ID` and approved `x-page-owner-env`. BLK-21 stays open until the deploy passes. Its source half merged at b2 dc8517b and its test half at 4dc5d85. `l-gaps-both-d` is building. `x-openssl-check` merged at b2 0abcb1e, so the live Fabric steps now refuse unless Homebrew libssl is OpenSSL 3. certifi 2026.11.20 and its bundle hash are recorded, and BLK-22 is closed. B-8 part 5 arm N is done: `l-gaps-both-n` merged at 4e5651c and `l-gaps-both-n-test` at 9394dec. That leaves `join_paths` and `concept_relationships` one-sided on databricks, so `l-gaps-both-d` is briefed next for C-8. Before the 18:49Z ruling, the lead logged the failures below. The reload rerun loaded both warehouses, then its verify step could not open Fabric SQL because the driver cannot load OpenSSL. That is the reload's second failure. The Aura reset then failed its TLS handshake on a self-signed certificate chain, before any wipe. That is the reset's first real failure. B-8 part 4 is done: `l-gaps-sandbox` merged at 17:58:45Z and `l-gaps-sandbox-test` at 18:06:52Z. Phases 0, 1 and 2 are Complete, and the text of Phases 0 and 1 is now in `docs/b2/plan-history.md` (R16). The lead's plan edits from the scope rulings R9, R10, R12, R13, R17 and R18 are in. The design and proposal edits from `d-scope-docs` have merged. The Stage mypy fix after the O3 checkpoint merged in two halves, and full mypy is clean on b2, also at the stage O4 checkpoint. Phase 3 is In progress in stage O5, after the operator's kit fixes and rulings at b2 361ab55 and the kit merge `op/b2-scope` at b2 f1a5c35. The operator's B-4 go came at 07:58Z with the scope ruling file `docs/b2/inputs/scope-1128/scope-1128.md`. B-4 authoring started at 08:03Z. The Claude half finished at 09:23Z, with the validator passing. The operator accepted the GPT half (BLK-10 closed). The generator change is empty, and keying run 1 started at 15:32Z on the unchanged data hash. The operator's ruling stamped 15:31Z cuts B-4 to the slice of questions whose keys agree within a 2-hour Codex window. Under the operator's speed ruling stamped 15:50Z, the lead decides blocks itself and logs each call on the board. BLK-5 to BLK-15 are closed. The kit fix `op/b2-leakscan` merged as e5575f2 under the operator ruling stamped 15:54Z, and the leak scan ran once with no leak. `x-record-azure-fixtures`, `q-check-shapes`, `l-one-sql-tool`, `r-plan-model`, `s-compare`, `q-regenerate-data`, `l-certified-sql`, `q-business-spec-2` (B-3), `q-check-facts-2`, `r-input-manifest-2`, `q-check-mix`, `s-extract`, `c-federation-check`, `l-metadata-graph`, `r-bench-run`, `s-scores`, `q-check-rerun`, `q-check-floor`, `s-leak-scan`, `l-certified-nodes`, `r-sealed-inputs`, `r-report-core`, `r-infra-start`, `s-b1-schemas` (B-6), `s-report-columns`, `r-report-effort` (B-9 report part 2), `x-stage-mypy-o3`, `x-stage-mypy-o3-tests`, `d-scope-docs`, `d-stale-docs`, `r-report-routes` (B-9 report part 3a), `x-dbx-governance` (B-10, the Databricks governance row), `d-stale-docs-2`, `r-report-groups` (B-9 report part 3b), `r-report-failures` (B-9 report part 3c), `r-report-layer` (B-9 report part 3d), `d-stale-docs-3`, `r-report-disclose` (B-9 report part 3e) `x-neo4j-load` (B-10, the Neo4j model row), `l-knowledge-parity` (B-8 part 1, with all 25 gap pairs open) `x-dbx-build-output` (B-10, the Databricks build output row) `x-live-ops` (C-3 live bodies, part 1, merged 16:35:34Z) `l-gaps-arm-n` (B-8 part 2, the arm N semantic models gap, merged 16:48:47Z) `x-live-aura` (C-3 live bodies, part 2, the Aura reset, merged 16:58:28Z) `x-live-deploy` (C-3 live bodies, part 3, the deploy and the live key check, merged 17:09:06Z) and `l-gaps-arm-d` (B-8 part 3, the three one-sided gaps on arm D, merged 17:24:18Z) have merged. The C-3 live bodies are all on b2. The operator's ruling stamped 15:35Z splits B-8: C-3 and C-4 do not wait for it, and C-8 needs only that no one-sided gap is left. 18 gap pairs remain. Only the two databricks pairs for `join_paths` and `concept_relationships` are one-sided. B-8 part 4, the arm N sandbox gap, is split three ways by path on the pinned test ratio. `l-gaps-sandbox-fakes` merged at 17:42:58Z. `l-gaps-sandbox`, the source change, merged at 17:58:45Z, and `l-gaps-sandbox-test` merged at 18:06:52Z.

B-4 is done (16:15Z): all 48 questions have agreeing keys, and Track Q is Complete.

The B-10 "Databricks build output" row drops only `sql/` and `deploy_plan.json` from git (BLK-13 answer). B-8 stays open until the parity test's open gaps are fixed in the layers. B1 is done, so Phase 4 is In progress beside Phase 3. C-2 is done. C-1 is approved with a $100 cap and `--max-calls 180` (operator ruling stamped 15:48Z). BLK-12 and BLK-16 are closed. C-1 is done at 16:55:10Z: the operator ran it under BLK-17 option 1, and the agreement table is `docs/b2/c1-rescore.md`. BLK-17 is closed. The operator wrote the recorded Aura id at 16:26Z. BLK-18 closes when `x-live-aura` merges and reads it. The plan turns revision 4 of the proposal in `docs/plans/fix-benchmarking.md` into phases. The operator attended Phase 0 and Phase 1. After the approval, the lead runs Phases 2 to 8 with no more questions.

## Proposal recap and done when

The proposal recap, its decisions and Phases 0 and 1 moved to `docs/b2/plan-history.md` on 2026-11-28, by scope ruling R16. The move changes no rule. `docs/b2/design.md` binds the rules, and only sections 6 and 9 of the proposal stay live as scope (R18).

**Done when:**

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
- **Scope fence check:** Each brief is saved under `docs/b2/briefs/` with the list of paths the branch may touch. The fence finds the brief from the branch name. Each list also covers the matching `tests/` paths and the docs the brief names. `pyproject.toml` and `uv.lock` are allowed only for dependency removals. The fast check fails a branch that changes any other path. Only the lead can widen a list, and each change gets a ruling in the audit log. The fence applies to work branches only. The lead's own commits on `b2` may touch `docs/`, plus `eval/questions` for the C-5 import. Scope ruling R9 leaves that import unused, so no scored question text goes there.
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
B1 done ──> C-2 ─────────────────────────────────────┴──┴──> C-3 ──> C-4 ──> C-5 ──> C-7 ──> C-8 ──> C-9 ──> C-10 ──> C-11 ──> C-12 ──> C-13 ──> C-14
```

C-3 also needs B-4 and B-5. C-4 also needs B-7 and B-9. C-8 also needs B-8 and B-9. C-5 keeps only the seal and the hash record, by scope ruling R9, and C-6 is removed, by R13.

### Limits on parallel work

- **Builders at once:** At most 4 builder or author subagents run at once while B1 runs, and at most 6 after. B1 runs on the same machine.
- **Heavy checks:** The fast-check script holds one of two slots, as the proposal's section 8 says. The operator kept two slots after B1 on 2026-11-28 and added no third. With no local pytest, each check holds its slot for less time.
- **Docker:** One container at a time, only after B1 ends, and only after `docker ps` shows none running.
- **Live steps:** One live step at a time, except C-1 beside C-2.

### File ownership

- **One owner per path:** Each open branch owns the paths its brief names. The board lists them. The lead does not start a branch that would touch a path another open branch owns.
- **Shared files:** The knowledge YAML, the question files and the plan file in `eval/plans/` each have one owner track: L, Q and R. Another track that needs a change there asks the lead, who adds it to the owner's next branch.
- **Lead-only files:** Only the lead writes the board, the audit log, `blocked.md` and merge commits on `b2`.
- **Operator-only files:** No session writes the setup files listed in Phase 1, in `docs/b2/plan-history.md`.

## Stages

The operator decided on 2026-11-27 that B2 runs in stages of about 5 hours. The same day the operator chose that the lead goes on from one stage to the next by itself. It stops only when no track can go on without the operator. The one approval still covers all the work inside the plan. On 2026-11-28 at 23:46:33Z the operator ruled, with the user's agreement, that a stage ends when its planned work is done, not on the clock. That ruling also added step notes.

**Stage rules:**

- **Step notes:** When a step such as C-4 or B-9 turns Done, the lead appends 5 to 10 lines to `docs/b2/steps.md` under `## <step id>`. The note covers what the step delivered, its spend against its cap, the rulings and BLKs that shaped it, its departures from the plan and the follow-ups left open. A note never stops the lead and needs no review. It holds no question text, keys, SQL, scores or arm answers. A scored section is never split, so its note comes after the whole section ends. Notes start with C-4. Steps done before then get no notes.
- **Stage report:** When the stage's planned work in the Estimated stages table is done, at a point where no merge is half done, the lead writes `docs/b2/stages/stage-<name>.md` and commits it on `b2`. A name is `O` or `L` and a number, such as O2. The report opens with a short summary rolled up from that stage's step notes. It lists what merged, what is in flight on branches, spend against each cap, open `blocked.md` entries and the next stage's planned work. It holds no question text, keys or SQL, because the scored questions stay out of git until the last scored run ends. The lead then goes on with the next stage. Running work goes on across a stage report. Earlier stage reports stay as they are.
- **Backstop:** Five hours is a backstop only. If a stage runs past about 5 hours, the lead writes an interim checkpoint in its stage file and goes on.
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
| L3 | C-4 dev pilot, then C-5 seal and hash record. A ceiling or floor adds 4 to 8 h, which becomes its own stage. | 1.5 to 3 h |
| L5 | C-7 final deploy and live key check, C-8 tag, C-9 P0. | 3.5 to 5.5 h |
| L6 | C-10 B2.a. | 2.5 to 5 h |
| L7 | C-11 B2.b. | 2.5 to 5 h |
| L8 | C-12 second model, then C-13 write-up and C-14 hand-off. The write-up is drafted during L6 and L7. | 4 to 6 h |

So B2 takes about 12 to 16 stages, about 5 to 9 offline and 7 live. Stage L4, the C-6 coverage check, was removed on 2026-11-28 by scope rulings R9 and R13, and the later stages keep their names.

## Phases

### Phases 0 and 1

**Status:** Both Complete: Phase 0 on 2026-11-27 and Phase 1 on 2026-11-27T22:03:08Z. Their full text moved to `docs/b2/plan-history.md` on 2026-11-28, by scope ruling R16. That file also holds the launch kit, the permission rules, how the lead runs Codex and the worktree notes after BLK-1.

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
- **Rulings that sit beside the doc:** The audit log at 2026-11-27T23:56:37Z holds two rulings later phases need: a Codex revision run that fails twice starts the whole-half fallback (proposal 5.3), and C-3 after a ceiling reruns as design 7.1 sets out. Scope ruling R17 has since made a ceiling a stop, so that second ruling no longer applies.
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
- [x] Track Q: B-3 business spec, then B-4 questions and keys. A Claude author and GPT through Codex each write half, and each keys the other's half, from separate author views. Codex runs directly on the operator's ChatGPT login. Before the first authoring run, the lead records the commit and data hash both authors start from. The order is: author, trap notes, one generator change, then keying, so both keys run on planted data. After the generator change, the lead reruns the author queries on the planted data in the sealed area and marks each confirmed `needs_trap` key final. Before the first keying run, the lead records the data hash again, and the freshness test pins that one. The lead dedupes clashes. They alternate between the authors, and the design doc's seed picks who replaces the first one. Both keys and both route keys match for every question.
- [ ] Track L: B-5 layer changes, then B-8 knowledge parity. An item one platform cannot express goes in `semantic/shared/parity/not_expressible.yaml`, with its item id, the platform and a one-line reason.
- [x] Track S: B-6 B1 answer schemas and B-7 scorer, with the scorer test suite.
- [x] Track R: B-9 runner with the report code run on simulated scores, then the run-script rows of B-10. Done 2026-11-29T02:07:36Z, when `r-report-tables` merged tables 15 and 18.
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
- 2026-11-28T15:27:59Z Track Q: the operator accepted the GPT half of authoring run 1 (BLK-10). The one generator change is empty, because all 48 keys are final and every trap note describes data already present. `--rerun` passed all 48. The data hash before keying is `f9650b5a…98f1`, unchanged. Keying run 1 starts next: the Claude key checker keys GQ01-24 and Codex keys CQ01-24.
- 2026-11-28T15:33:00Z Track Q: the operator ruling stamped 15:31Z cuts B-4 to a slice. Codex gets at most 2 hours of wall-clock time on B-4, from 15:32Z to 17:32Z. The scored set is every question whose two keys agree inside that window, plus the dev questions C-4 needs, and C-3 onward run on it. One background key checker does the rest of B-4. Questions whose keys agree before the C-8 tag join as a second sealed batch before C-9. Keying run 1 started at 15:32Z on both halves.
- 2026-11-28T15:35:14Z Track L: the operator ruling stamped 15:35Z splits B-8. C-3 and C-4 do not wait for it. `l-knowledge-parity` merges when `op/b2-leakscan` merges, with all 25 gap pairs open. One branch per arm fixes the 5 one-sided gaps before C-7. One background branch takes the 10 gaps missing on both arms and ships only if it merges before the C-8 tag. The B-8 done rule for C-8 is that no one-sided gap is left.
- 2026-11-28T16:20:59Z Track X: the B-10 row "Databricks build output" `x-dbx-build-output` merged (b2 bbdc0b8, reviewed tip 5e921f8, round 2 APPROVED, merged tip edc4dce). The deploy builds its plan in memory from the manifest, and the committed `sql/` and `deploy_plan.json` are gone, as the BLK-13 answer says. Track X stays open for the lint trackers and the C-3 live bodies in `x-live-ops` and `x-live-deploy`. Phase 4: C-1 is Blocked on BLK-17.
- 2026-11-28T16:01Z Track X: the B-10 row "Neo4j model" `x-neo4j-load` merged (b2 b79528c, reviewed tip 40d2ae8, nit pass APPROVED after round 2). The Neo4j load is one hand-written `load.cypher` from the built graph, with a prune after every batch, and every load statement seeks an index. Track X stays open for the Databricks build output row and the lint trackers.
- 2026-11-28T16:15Z Track Q: B-4 is done. The 15:31Z slice ruling's key comparison ended inside the Codex window, using authoring 1, keying 1 and revise 1 of the Codex budget. All 48 questions have two agreeing keys and route keys, after the lead's settle calls in the audit log, so the scored set is the whole set and no second batch is due. Track Q is Complete. C-3 now waits only on the `deploy_layers.py` body, which follows `x-dbx-build-output`.
- 2026-11-28T23:23:06Z Track X: the B-10 Tests row `x-dead-stubs` merged (reviewed and merged tip 2bf2f68, round 1 APPROVED). It deletes the shared fixture and the two stubs that only the deleted run-script tests used. Track X stays open for the lint trackers.
- 2026-11-29T00:16:34Z Track R: B-9 go rules `r-go-rules` merged at b2 769d230. The reviewed tip is be4969b, which round 1 APPROVED, and the merged tip is 5b67ace after one asked-for `git merge b2`. The CI run is 46203996289. `pharma-score report` now takes a required `--plan`, checks G1, G2, G3, G4 (p0 only) and G6 for each phase, and exits 1 when any rule fails. Eval src stays at 8002 and eval tests drop to 7286. B-9 stays open for tables 15 and 18. C-4: the pilot run ended at 00:16Z with all 24 runs ok, at $5.02 agent spend. Scoring has started.
- 2026-11-29T02:07:36Z Track R: `r-report-tables` merged at b2 38970ba. The reviewed tip R is f1c2a59, which round 0 APPROVED, and the merged tip is a4a2378 after an APPROVED nit pass. The CI runs are 46213416749 and 46214020229. The report adds table 15, Extractor agreement, and table 18, the second-model side comparison, and `eval/plans/c12.yaml` holds the C-12 plan. The eval source and test counts did not rise. B-9 is done.
- 2026-11-29T04:03:32Z Track S: `s-schemas-hash`, the schemas hash part of pre-tag item S-7, merged at b2 dc9b6d9.
  - **Review:** Round 2 APPROVED tip 7666773 after fix round 1, then the nit pass at ca9d09d was APPROVED.
  - **Merge:** The merged tip is 776e653, a clean merge of b2 checked with `--reviewed`, on CI run 46222851978.
  - **What it does:** `pharma-score extract`, `scores` and `report` now take a required `--manifest`. They refuse unless the folder that holds `--schemas` hashes to the manifest's `holdout_sha256`. The real pilot passes the check against `runs-local/b2/pilot-manifest.json`.
  - **Also in it:** The member quote check casefolds, and the full mypy error in `test_bench.py` is fixed.
  - **Line counts:** The eval source and test counts did not rise.
- 2026-11-29T03:10:55Z Track S: `s-section-scope`, pre-tag items S-2 to S-5 and S-9, merged at b2 27d1e42. The reviewed tip is 83f6e8e, APPROVED after fix round 1, and the merged tip is 711e794. The CI run is 46218962645. The go rules and the infra stop now run per section. An exhausted run counts as done for moving on, and G2 still fails it. `--resume <section>` reruns that section's exhausted and unfinished runs under the $50 reserve, counting only its own records. An infra attempt's partial usage counts toward the cap. CQ04 is out of the `b2` plan. `s-schemas-hash` is building.
- 2026-11-29T03:03:39Z Track S: `s-score-normalize`, pre-tag item S-1, merged at b2 bd3dc0c. The reviewed and merged tip is d38e923, APPROVED after fix round 1, and the CI run is 46218005722. A tolerance fact now reads one number from a text value, with no guessed value. The member check folds dashes and width. A set's quote check runs per member, and the scoring CLI drops the B1 holdout defaults. Rule 4 is cut, which is the must-fix Later item. Rule 7 moved to `s-schemas-hash`. The offline pilot rescore is in the audit log. `s-section-scope` is in review, and `s-schemas-hash` waits for it.
- 2026-11-29T02:20:43Z Track S: `s-prompt-shape`, pre-tag item S-6, merged at b2 c2002ff. The reviewed and merged tip is 23a97eb, which round 0 APPROVED, and the CI run is 46214887961. Every arm's prompt now has one shape: a shared opening, the arm's tool list with one-line purposes, and one shared final-answer block. P0 is the first run on these prompts, and the C-4 pilot used the old ones. The eval test count did not rise. `s-score-normalize` and `s-section-scope` are building.
- 2026-11-29T01:13:26Z Track R: `r-extract-sample` merged at b2 9cdf4ed. The reviewed tip is 6c6a73a, which round 0 APPROVED with no findings, and the merged tip is 7a88ae0 after one asked-for `git merge b2`. The CI run is 46209910036. `pharma-score extract --sample <plan>` draws the seeded O-28 sample, 8 per arm per section, into `extract-sample.jsonl`. `eval/config/sonnet/harness.yaml` holds the Sonnet 5.5 harness. Before this, at 01:07Z, `r-plan-harness` merged at b2 20dd97d, so a plan can name its harness. B-9 stays open for tables 15 and 18 in `r-report-tables`.
- 2026-11-29T01:29:38Z Track R: `r-run-sections` merged at b2 a668089 (reviewed tip 95e0c55, round 0 APPROVED, merged tip ddb3885, CI run 46211230808). `pharma-bench run --plan` now runs one section per call, `cap_usd` is per section, and `eval/plans/b2.yaml` holds phases p0 and b2. `r-report-tables` started for tables 15 and 18 and `eval/plans/c12.yaml`.
- 2026-11-28T23:12:11Z Track R: the B-10 run-script row `r-run-scripts` merged (b2 93c5edc, reviewed and merged tip c365fca, round 1 APPROVED). The nine `scripts/runs/*.sh` scripts and their four test files are gone, because `pharma-bench run --plan` and `scripts/live/bench.py` replace them. Track R stays open for B-9: the go rule checks in `r-go-rules`, and tables 15 and 18.
- 2026-11-28T21:09:02Z Track R: B-9 report part 3f `r-report-tail` merged (b2 merge of 52ec558, reviewed tip 5d84eb1, APPROVED with a nit pass). The report adds table 17, the C-1 re-score agreement with its two-readings line, and table 24, the items a platform cannot express plus the open gaps neither arm got. The eval source stayed level and the eval tests went down 1 line. B-9 stays open for tables 15 and 18, which wait on the second extraction and the C-12 runs, and for the G6 and go rule checks.
- 2026-11-28T15:45:49Z Track R: B-9 report part 3e `r-report-disclose` merged (b2 merge of 1117281), after round 1 APPROVED with no findings. The report adds table 16 (spec facts the live key check skips), table 19 read from `docs/b2/design.md`, the [O-4] line and the policy break disclosure. The eval source stayed level and the eval tests went down 1 line. B-9 stays open for tables 15, 17, 18 and 24, and for the G6 and go rule checks. Track X: `x-dbx-build-output` (B-10, the Databricks build output row) started at 15:37Z.
- 2026-11-28T15:05:52Z Track R: B-9 report part 3d `r-report-layer` merged (b2 merge of 9483011), as is after round 2 APPROVED with one nit. The report adds table 7 (cost and time per fully right answer, with the fixed and hidden cost lines), table 22 (layer use) and table 23 (the Genie split). The run record gains the token, Genie latency and tool use fields, and scores.csv gains their columns plus `layer_calls` and `first_data_turn`. The eval source went down 3 lines and the eval tests stayed the same. B-9 stays open for tables 15 to 19 and 24, the [O-4] feature list, and the G6 and go rule checks.
- 2026-11-28T13:32:03Z Track R: B-9 report part 3c `r-report-failures` merged (b2 merge of 3aeb3a2), as is after round 2. The report adds table 12 (drift), table 13 (failed runs by class, with strict without F1) and table 14 (missing Genie route scores). scores.csv gains the `batch` and `failure` columns. Two test rows go to the next report branch. B-9 stays open for tables 7, 15 to 19 and 22 to 24, and for the G6 and go rule checks.
- 2026-11-28T12:29:38Z Track R: B-9 report part 3b `r-report-groups` merged (b2 merge of 96ec24f, reviewed tip 0d8366d). The report adds tables 10, 11, 20 and 21 from the scores rows and the question tags, under a new `## D against N` section. The eval source and test counts went down. B-9 stays open for report part 3c, `r-report-failures`, which covers tables 12, 13 and 14.
- 2026-11-28T11:42:28Z Track R: B-9 report part 3a `r-report-routes` merged (b2 merge of 289dbf2). The report adds tables 4, 5, 6 and 9 from the scores rows and the skill tag. `over_refusal` is now empty outside allowed questions that look restricted. The eval source and test counts went down. B-9 stays open for report parts 3b and 3c.
- 2026-11-28T11:58:55Z Track X: the B-10 row "Databricks governance" `x-dbx-governance` merged (b2 merge of 7bfd347, reviewed tip 3638595, round 2 APPROVED). Governance is now two hand-written `.sql` files under `semantic/databricks/governance/`, with a drift test against the knowledge. Track X stays open for the Neo4j model row (BLK-14), the Databricks build output row (BLK-13) and the lint trackers.
- 2026-11-28T12:21:22Z Lead docs: `d-stale-docs-2` merged (b2 merge of debefbc). Stale lines in six project docs and the generated governance lines now match the code. The report table lists, the `pharma-neo render` lines and the rest of the stale lines wait for a final docs pass.
- 2026-11-28T10:08:34Z Track R: B-9 report part 2 `r-report-effort` merged (b2 merge of 24649ad). The report now gives the D minus N effort ranges, the SQL quality table and the safety table (R4 to R7). Metadata tool statements no longer count as data statements in `first_sql_ok`. B-9 stays open for report part 3.
- 2026-11-28T09:30:39Z Track S: `s-report-columns` merged (b2 ed7486c). It adds the `first_sql_ok`, `sql_origins`, `gov04_deprecated` and `gov04_sandbox` scores columns. After two fix rounds it merged with one finding open: `first_sql_ok` counts `uc_describe` statements as data statements. `r-report-effort` fixes that and adds the R4 to R7 report tables.
- 2026-11-28T09:10:52Z Track S: B-6 `s-b1-schemas` merged (b2 a5258d4). It adds the typed B1 answer schemas in `eval/b1_schemas/` for the C-1 re-score. That ends the B-6 and B-7 item. `s-report-columns` adds the R5 and R6 scores columns for the B-9 report.
- 2026-11-28T09:04:23Z Track L: B-8 is Blocked on BLK-11 in `docs/b2/blocked.md`. Part 1 `l-knowledge-parity` passes its tests but adds 144 semantic test lines, with no fully covered test left to delete. It parks unpushed until the operator rules.
- 2026-11-28T08:55:51Z Track R: `r-infra-start` merged (b2 980ada3). `pharma-bench run` now stops at phase start when earlier records already reach the infra limit. B-9 stays open for report parts 2 and 3. Track L: the B-8 parity test found 113 items that reach one layer arm or neither. Each is a layer fix, so B-8 gains fix branches after part 1.
- 2026-11-28T08:43:40Z Track R: B-9 part 4 `r-report-core` merged (b2 dc9ffa4). It adds report tables 1 to 3 on simulated scores, with R3, R13 and the proof that `scores` reads only `--schemas` (R11). B-9 stays open for the infra stop at phase start (`r-infra-start`, started) and the other report tables. Track L: B-8 started with part 1 `l-knowledge-parity`.
- 2026-11-28T08:31:08Z Track L: B-5 part 4 `l-certified-nodes` merged (b2 85d0cc7). It adds the certified query nodes, the `get_context` output and the knowledge text without the dropped tools. That ends B-5. Next in L is B-8 knowledge parity, so the Track L item stays open. It changed business spec lines 169, 232 and 308, so the author view is rebuilt once the Claude author run ends.
- 2026-11-28T08:23:58Z Track S: `s-leak-scan` merged (b2 9ccf020). It adds `scripts/b2/leak_scan.py`, the G5 leak scan of scope ruling R12. Running it at the tag waits on its allow rule, BLK-9. `s-b1-schemas` (B-6) started. The B-6 and B-7 item stays open for it.

### Phase 4: live preparation

**Status:** Complete, 2026-11-28T21:25:54Z, under the operator's C-3 ruling. The deploy counts as done, and every key check fail is sorted. The case fixes run beside C-4 and finish before C-5 seals. Earlier: In progress, 2026-11-28T05:53:23Z, beside Phase 3 as its Assumptions allow, because B1 is done.

**Goal:** B1 is re-scored, federation is measured, and the new data and both layers are live for the first time.

**Assumptions:**
- B1 is done. The watcher has written the done marker.
- The approval covers every live action used here.

**Risks:**
- **Federation fails a feature:** The exposure table marks it missing for arm D. No arm gets a copy of Fabric data.
- **A live step fails twice:** The stop rule fires and the track goes to `blocked.md`.

**Checklist:**
- [x] C-1 B1 re-score, beside C-2.
- [x] C-2 federation check. The design doc gets the time budget.
- [x] C-3 load and first deploy, after B-4, B-5 and C-2. Done 2026-11-28T21:25:54Z under the operator's C-3 ruling: the fourth run's four deploy calls passed, so the deploy counts as done, and BLK-21, BLK-23, BLK-24 and BLK-25 are closed. The key check fails are sorted in the audit log. Blocked 2026-11-28T20:20:31Z on BLK-24 in `docs/b2/blocked.md`: the reload and the Aura reset passed, and the deploy failed twice. At 2026-11-28T20:38:40Z the operator's fix (c) merged as `x-genie-keep-title`. Blocked 2026-11-28T20:49:07Z on BLK-25: the third attempt deployed all four calls, then the live key check could not start without `FABRIC_LAKEHOUSE_NAME`.

**Completion criteria:**
- The re-score agreement table and the federation results are committed under `docs/b2/`.
- **Operator ruling, 2026-11-28T21:25:54Z:** This rule replaces the earlier one, under which the live key check had to pass on the first deploy for every question. The deploy counts as done when its four deploy calls pass. When the key check run ends, the lead sorts every fail before seeing any arm answer on that question:
  - (a) A conversion or engine problem gets its key SQL rewritten in a portable form that gives the same key on DuckDB. The key does not change, so there is no rekey.
  - (b) An isolated key mismatch on live data drops the question, with the cause logged. There is no rekey and no Codex run.
  - (c) When 2 or more mismatches trace to the same live versus local data difference, such as one table, load or filter, they are not dropped. That track stops with one `blocked.md` entry as a data issue.
  - Each slow question is listed and sent back to its author, as before.
  - The lead stops and reports in `blocked.md` if more than 6 of the 40 scored questions are dropped, or if the dev set falls below 6.
  - The C-7 final deploy and key check recheck every question. One that still fails or is slow then is dropped, under the same limits.
  - Every fix and drop happens before C-5 seals.

**Validation:** The live scripts' logs and the live key check output.

**Notes:**
- 2026-11-28T06:33:53Z C-2: the script body `c-federation-check` merged at b2 00d28f3. The first live run was refused before any live call, because two settings are missing. C-2 is Blocked on BLK-7. C-1 waits for the B1 answer schemas and the new scores (Track S).
- 2026-11-28T07:58:29Z C-2: BLK-7 is closed by the operator's settings fix in the kit merge, so the lead runs the federation check once more.
- 2026-11-28T08:00:31Z C-2: the rerun stopped in its read-only checks, because the Genie space was not found. No live work ran. C-2 is Blocked on BLK-8.
- 2026-11-28T08:18:27Z C-2 is done. The operator closed BLK-8 with the profile fix. The federation check reran once on b2 85eacce, from 08:12:45Z to 08:16:10Z, and exited 0. The results are in `docs/b2/federation-c2.md`. The design doc fills O-3 with a 30-second budget per reference query. It fills O-4 with every feature working through federation, and O-29 with Genie spend not visible. C-1 still waits for the B1 answer schemas (Track S).
- 2026-11-28T17:12:21Z C-3 starts on b2 8fba895, whose CI is green, with all three live bodies merged. The lead runs `reload_warehouses.py`, then `deploy_layers.py` with the live key check, then `reset_aura.py`, one at a time. BLK-18 closes when the reset's identity gate passes. `l-gaps-arm-d` is still open, so its new arm D table docs reach Databricks only on a later deploy, as the 15:35Z ruling allows.
- 2026-11-28T17:13:44Z C-3 is Blocked on BLK-19. The reload refused before any upload, because `PHARMA_STAGING_VOLUME_PATH` is not set. The Aura reset refused before any connection, because the scored Neo4j settings are not set. Nothing was written or wiped, so neither counts as a failed live step. BLK-18 stays open until the reset's gate runs.
- 2026-11-28T17:53:52Z C-3 resumes on b2 2b87865, after BLK-19 closed on the answer stamped 17:53Z. `l-gaps-arm-d` has merged, so this deploy carries its arm D table docs. `l-gaps-sandbox` is still open, so its `tools.cypher` change reaches Aura only at a later reset.
- 2026-11-28T17:58:45Z C-3: the reload exited 1, its first real failure. Databricks loaded 29 tables, and the Fabric Load Table poll refused the regional `Location` host the 202 gave. The fix branch `x-fabric-op-poll` polls the Fabric API operation URL instead. The reload reruns after it merges, and the deploy and the reset wait. `l-gaps-sandbox` merged at b2 27db221 first, so the reset loads its `tools.cypher` change.
- 2026-11-28T18:16:02Z C-3: `x-fabric-op-poll` merged at b2 e4d4e6c. The reload reruns on b2 after its CI run is green. A second failure stops the step.
- 2026-11-28T18:28:12Z C-3 reload and deploy are Blocked on BLK-20. The rerun on b2 6a03bc4 loaded 29 Databricks tables and 14 Fabric tables, then `pharma-load verify` failed to open Fabric SQL: `mssql_python` could not load OpenSSL. It is the reload's second failure. The deploy's live key check uses the same driver, so it waits too. The Aura reset runs now, because it does not use that driver.
- 2026-11-28T18:29:26Z The C-3 Aura reset failed its TLS handshake to Aura on "self-signed certificate in certificate chain", before any connection or wipe. It is the reset's first real failure. All of C-3 is now Blocked on BLK-20.
- 2026-11-28T18:44:05Z C-3 is held by the operator on BLK-20 and BLK-18. The fixes are a Homebrew link to openssl@3 for the Fabric driver, and certifi as a declared dependency for the Aura root certificate, which every arm N connection needs. The user decides both. The lead retries none of the three live steps until told.
- 2026-11-28T19:23:50Z C-3: the reload passed at 18:59:58Z, and BLK-20 is closed. The Aura reset passed its second attempt on b2 fbc0fbc after `x-aura-certifi` merged, and BLK-18 is closed. Only the deploy with its live key check is left. It is Blocked on BLK-21 until `x-page-owner-env` merges.
- 2026-11-28T19:41:37Z C-3 is Blocked on BLK-23. The deploy on b2 35ea75a passed the page owner refusal and ran steps 0 to 307. Step 308, the first knowledge page POST, failed because knowledge pages are not enabled for the account. It is the deploy's first real failure. The Genie space and the live key check did not run. The lead does not rerun until the operator rules.
- 2026-11-28T19:46:17Z The operator ruled BLK-23 option (b): the knowledge pages stay out of B2's live deploy, as B1 did. `x-deploy-no-pages` is briefed to run B1's four deploy calls. C-3 stays Blocked until the deploy rerun passes.
- 2026-11-28T19:52:21Z Track L: B-8 part 5 arm D `l-gaps-both-d` merged at b2 7d58388. The join paths and concept relationships reach arm D in the Genie text, and the parity test has no one-sided gap left. The 16 gap pairs left are open on both platforms.
- 2026-11-28T09:10:52Z C-1: the B1 answer schemas merged at b2 a5258d4, so its offline inputs exist. C-1 is Blocked on BLK-12. The allow list has no rule for the `pharma-score` commands that run the re-score.
- 2026-11-28T16:55:10Z C-1 is done. The operator ran the four `pharma-score` steps under BLK-17 option 1, from 16:25:49Z, with `--max-calls 180`. Extract, audit and scores exited 0. Report exited 2 because the B1 schemas lack the B2 tags, and the operator's ruling stamped 16:50Z skips it for B1. The agreement table is `docs/b2/c1-rescore.md`: the old grader and the new scorer agree on 89 of 180 verdicts, and on 98 of 180 for correct against not correct. BLK-17 is closed.

### Phase 5: pilot and seal

**Status:** Complete, 2026-11-29T00:31:55Z. The pilot result is in design slot O-39, and the seal hash is in the audit log, so the validation passes. Earlier: In progress, 2026-11-29T00:23:38Z. C-4 was done, and the pilot revision batch for the slow questions ran before C-5 sealed. Earlier: C-4's live half was Blocked, 2026-11-28T21:55:50Z, on BLK-29 in `docs/b2/blocked.md`, because the live env has no role principal credentials. `r-pilot-inputs` has merged, and the question set run exited 0. `scripts/live/bench.py` merged at 22:14:39Z under the operator's BLK-28 ruling, and BLK-28 is closed. Earlier, 2026-11-28T21:52:56Z: Blocked on BLK-28. Earlier: In progress, 2026-11-28T21:25:54Z. C-4 starts now beside the C-3 fixes, under the operator's C-3 ruling. A dev question dropped after the pilot has seen it is logged as dropped after the pilot, and it keeps its pilot result unless the design says otherwise.

**Goal:** The dev pilot has run and its rules have been applied, and the 40 scored questions are sealed with their hash recorded.

**Assumptions:**
- Only dev questions run in this phase.

**Risks:**
- **A ceiling:** The lead stops the track and writes one `blocked.md` entry. No question moves, and the pilot does not rerun (design 7.3 P1, scope ruling R17).
- **A floor:** The lead runs the tool parity tests and the live key check, then stops the track and writes one `blocked.md` entry that gives both results. No fix reruns the pilot, and no question moves (design 7.3 P2, R17).

**Checklist:**
- [x] C-4 dev pilot, with the design doc's rules applied as fixed actions. Done 2026-11-29T00:23:38Z. All 24 runs are ok, at $5.02 of the $15 cap. Only P3 fires, so the track goes on, and the result is in design slot O-39. The go rules pass for `b2-pilot`.
- [x] C-5 seal. All 40 scored questions stay in the git-ignored sealed folder, and the lead records its hash. There is no draw (scope ruling R9). Done 2026-11-29T00:31:55Z. The hash of `<sealed>/run` is `0c4c1e24…c0cd` in the audit log, after the pilot revision batch rewrote the slow queries of CQ02, CQ12, CQ21 and GQ19.

**Completion criteria:**
- The pilot result is in the design doc, and the seal hash is in the audit log.

**Validation:** The pilot report and the recorded seal hash.

**Notes:**
- 2026-11-28T10:02:38Z Scope rulings R9 and R13 removed the holdout draw from C-5 and removed C-6. Gap fixes apply to dev questions only. The report states that layer scores are a floor on what a tuned layer would reach. The leak check is the one G5 scan at the tag (R12), in Phase 6. By R17, each unbuilt rare branch of the pilot rules is a stop with one `blocked.md` entry. Table 19 of the design doc lists which are built.
- 2026-11-28T10:57:43Z The two Risks lines on a ceiling and a floor still described reruns from the reserve and revision moves. They now match design 7.3 P1 and P2 under R17: each one is a stop with one `blocked.md` entry.

### Phase 6: freeze and P0

**Status:** Complete, 2026-11-29T05:05:14Z. Validation: P0 passes go rules G1 to G4, and G6, on `b2-start`. All 24 runs are ok, at $4.57 of the $25 cap. Earlier, 04:33:58Z: C-8 is done: `b2-start` is on e651856 and the manifest is written. C-9 P0 is running. Earlier, 00:47:41Z: C-7 is done, with no question dropped. Next is C-8, after tables 15 and 18, the O-25 draw, the gateway check and the plan files. Earlier, 00:33:24Z: C-7 starts with the fixed deploy script, which also runs the live key check. Before the C-8 tag, the lead also fills O-24 and O-25, and Track R builds report tables 15 and 18 on simulated scores, as design section 11.4 says. Earlier: Pending.

**Goal:** The tag `b2-start` freezes the setup, and P0 passes its go rules on it.

**Assumptions:**
- Every condition in the proposal's section 5.4 holds before the tag.

**Risks:**
- **P0 finds a defect:** The fix lands, the tag moves and P0 runs again. A second P0 failure goes to `blocked.md`.

**Checklist:**
- [x] C-7 final deploy and live key check. Done 2026-11-29T00:47:41Z: all four deploy calls passed, and 46 of 48 key checks pass, with CQ18 and GQ20 kept under BLK-26 (ii). No question is slow, and none is dropped.
- [x] C-8 tag and manifest. The lead runs the G5 leak scan first, and a hit or a failed run stops the tag (scope ruling R12). Done 2026-11-29T04:33:58Z on the user's go relayed by daz. G5 hit only GQ11 and CQ04, with CQ04 dropped. `b2-start` is on e651856, and `runs-local/b2/b2-manifest.json` pins it with holdout hash `7e9cf917…a87`.
- [x] C-9 P0, one run at a time. Started 2026-11-29T04:33:58Z: 24 runs, one worker, $25 cap. Done 2026-11-29T05:05:14Z: 24 of 24 ok, $4.57, and go rules G1 to G4 and G6 pass.

**Completion criteria:**
- The tag exists, the manifest is written, and P0's go rules pass.

**Validation:** The runner's P0 report.

**Notes:** None yet.

### Phase 7: scored runs

**Status:** Complete, 2026-11-29T10:56:01Z. Validation: every section report and the second-model table exist in `eval/results/b2/report.md`, and the runner's final lines show `section done` for each section. No cap was passed: B2.a $21.95 and B2.b $21.68 of $60 each, and C-12 $4.24 of $20. Earlier: In progress, 2026-11-29T10:12:32Z. C-10 B2.a and C-11 B2.b are done and scored. C-12, the second model, is next. The query-history read waits on daz's export. Earlier: In progress, 2026-11-29T07:53:43Z. C-10 B2.a is done, and C-11 B2.b is running. Earlier: In progress, 2026-11-29T05:27:01Z. BLK-32 is Resolved, and C-10 B2.a is running. Earlier: Blocked, 2026-11-29T05:20:49Z, on BLK-32 in `docs/b2/blocked.md`: the B2.a run was refused at start, at $0. Earlier: In progress, 2026-11-29T05:18:47Z. daz gave the go at 05:18Z after the sealed review found no critical issue. CQ19 leaves the headline under the pre-registration at 5663382, and C-10 B2.a is running. Earlier: Pending, held, 2026-11-29T05:05:14Z. Under daz's 05:05Z ruling, B2.a starts only on daz's go, after toq reviews the P0 results and the setup and code at `b2-start`, and a sealed reviewer reviews the scored questions. Earlier: Pending.

**Goal:** B2.a, B2.b and the second-model runs are done, scored and reported.

**Assumptions:**
- The tag never moves in this phase. Only `docs/` may change, and the guard hook enforces it.

**Risks:**
- **A section fails its go rules twice:** The stop rule fires.
- **Long runs:** The watcher checks the run log every 5 minutes.

**Checklist:**
- [x] C-10 B2.a, with its section report. Started 2026-11-29T05:18:47Z: 39 scored questions on W, D and N, so 117 runs, one worker, $60 cap. Done 2026-11-29T07:52:20Z: 117 of 117 ok, $21.95, go rules G1, G2, G3 and G6 pass. The section report is `eval/results/b2/report.md`, which is git-ignored.
- [x] C-11 B2.b, with its section report. Started 2026-11-29T07:53:43Z on daz's 07:58Z go: 117 runs, one worker, $60 cap. Done 2026-11-29T10:11:35Z: 117 of 117 ok, $21.68, go rules G1, G2, G3 and G6 pass for `b2 b2a` and `b2 b2b`. The section report is `eval/results/b2/report.md`, which is git-ignored.
- [x] C-12 second model. Started 2026-11-29T10:14:35Z on `eval/plans/c12.yaml`: 5 questions on W, D and N in 3 sections, so 45 runs, $6.66 per section. Done 2026-11-29T10:56:01Z: 45 of 45 ok, $4.24 of the $20 C-12 cap, with $1.35, $1.50 and $1.38 for s1, s2 and s3. s2 waited on BLK-33 from 10:26:58Z to 10:28:56Z. Scored with 0 audit violations and 0 of 288 SQL statements unparsed. Table 18 is in `eval/results/b2/report.md`.
- [x] Beside the runs, the lead drafts the write-up from each section report as it lands. Done 2026-11-29T10:56:01Z: the per-section notes for C-9 to C-12 are in `docs/b2/steps.md`, and C-13 builds the write-up from them.

**Completion criteria:**
- Every section report and the second-model report exist, and no cap was passed.

**Validation:** The runner's reports and its final log lines.

**Notes:**
- 2026-11-28T10:02:38Z Scope ruling R10: after C-12, once the scores are frozen, the lead commits all 40 questions and keys under `docs/b2/questions/`. The commit copies the hashed subfolder whole, and the report prints the manifest hash.

### Phase 8: write-up and hand-off

**Status:** Complete, 2026-11-29T11:23:25Z. C-13 and C-14 are done, and quick's hand-off review fixes are in. The stop item is ticked in this last docs commit, and the lead runs `launch.py stop` on daz's go. Before this, at 11:20:28Z: C-13 is done: `docs/b2/write-up.md` carries the tagged 39-question tables as the code-of-record view and cites the 38-question headline in MAIN `docs/runs/b2-report.md`, with quick's script hashes. quick's review found no high or medium item, and its 6 fixes are in. C-14 is done: `docs/b2/handoff.md` gives the SHA rule, the audit log and the blocked list, with no entry open. The stop of the lead and the watcher waits for daz's go. Before this, at 11:14:26Z: The C-13 draft at `docs/b2/write-up.md` has toq's fairness facts. It waits on daz's ruling of how to make the 38-question headline that the CQ19 pre-registration needs, with no code change. Before this, at 11:13:05Z: The C-13 draft is at `docs/b2/write-up.md`. It waits on toq's fairness facts from daz and on daz's word on the CQ19 call. Before this, at 11:07:47Z: The scores are frozen at 10:58:03Z, and the R10 question commit is b2 3ba062fc52b6827f097caa7011c3fdbf73046cb5. C-13 is next. Before this, at 10:56:01Z: C-13 starts from the section notes in `docs/b2/steps.md` and the report. The R10 question commit waits on daz's word that the scores are frozen.

**Goal:** The report is done and one SHA on `b2` is ready for the operator.

**Assumptions:**
- The operator merges and pushes `main`. No session does.

**Risks:**
- **Report drift:** A number typed by hand can drift from the runner's output. The report code builds every table.

**Checklist:**
- [x] C-13 write-up with every table the design doc names, plus the disclosures. Done 2026-11-29T11:20:28Z, `docs/b2/write-up.md`.
- [x] C-14 hand-off: the final SHA, the audit log and the list of `blocked.md` entries. Done 2026-11-29T11:20:28Z, `docs/b2/handoff.md`.
- [x] Stop the lead and the watcher with the launch script. Ticked 2026-11-29T11:23:25Z in the last docs commit, ahead of the stop. The lead runs `launch.py stop` on daz's go.

**Completion criteria:**
- The report is on `b2`, reviewed, and the hand-off names one SHA.

**Validation:** The reviewer's APPROVED on the final SHA and a fresh build of the report that matches the committed one.

**Notes:** None yet.
