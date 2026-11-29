# B2 operator sheet

As of 2026-11-28 06:36 UTC, b2 at 97baddd.

daz refreshes this sheet at each stage break. The full steps are in the [runbook](b2-runbook.md), and the pending work is in the [refinements plan](b2-refinements.md).

## Cheat sheet: stages and steps

As of 2026-11-29 11:27Z, b2 at 7171d03. The source is `docs/plans/fix-benchmarking-plan.md` on b2, the step notes in `docs/b2/steps.md`, `docs/b2/audit-log.md` for entries newer than the plan's status line, and section 8 of `docs/plans/b2-refinements.md` on main for operator rulings not yet on b2.

O is offline and L is live. A stage ends when its planned work is done, not on the clock. The lead then writes `docs/b2/stages/stage-<name>.md`. Five hours is only a backstop: a stage that runs past about 5 hours gets an interim checkpoint in its stage file, and the lead goes on. From C-4 on, when a step turns Done the lead adds a short note to `docs/b2/steps.md`, and a note never stops the lead.

| Stage | What happens | State |
|---|---|---|
| O1 | Design doc. Business spec and cleanup start. | Done |
| O2 to O6 | Offline build: questions, layers, scorer, runner, cleanup. Live steps ran beside it from O5. | Done. O6 ended in a stop on BLK-29. The O6 kit fix and the stage mypy fix are merged. |
| O7 | Offline work on the B-9 go rule checks, the C-4 pilot live and the C-5 seal. | Done. Ended 00:39Z, when C-4 and C-5 were done. Its report replaced the 22:47Z stop report. |
| O8 | More offline build, only if it runs long. | Not needed. L5 followed O7. |
| L1 | C-1 and C-2. | Done, inside the O stages |
| L2 | C-3. | Done, inside stages O5 and O6 |
| L3 | C-4 and C-5. | Done, inside stage O7 |
| L4 | Removed with C-6. | Removed |
| L5 | C-7, C-8 and C-9. | Done. Started 00:39Z and ended 05:05Z, when C-9 was done and Phase 6 was complete. Its report is `docs/b2/stages/stage-L5.md`. |
| L6 | C-10. | Ended. It started at about 05:18Z on daz's go, after toq's P0 review and the sealed question review found no critical issue. It ended at 05:20:49Z on BLK-32, when the first B2.a start was refused at $0. Its report is `docs/b2/stages/stage-L6.md`. |
| L7 | C-11. | Done. Started 05:27:01Z on daz's kickoff after BLK-32 was resolved, and ended 10:14:35Z, when C-12 started. It ran C-10 B2.a, which moved here when L6 ended on the block, and C-11 B2.b. Its report is `docs/b2/stages/stage-L7.md`, written at 10:56:01Z, and it also covers L8 up to the end of C-12. Phase 7 is Complete at 10:56:01Z. |
| L8 | C-12, C-13 and C-14. | Done. Started 10:14:35Z. C-12, C-13 and C-14 are done. Phase 8 is Complete at 11:23:25Z, so every phase in the plan is Complete. The lead ran `launch.py stop` at 11:27Z on daz's go. |

| Step | Plain meaning | State |
|---|---|---|
| B-2 | Write the design doc. | Done |
| B-3 | Business spec and data dictionary. | Done |
| B-4 | Write and key the 48 eval questions, with two authors. | Done |
| B-5 | Change the semantic layers. | Done |
| B-6 | B1 answer schemas. | Done |
| B-7 | The new scorer. | Done |
| B-8 | Same knowledge on every arm. | In progress. No one-sided gap is left, and no knowledge reached arm D only through the knowledge pages. The gaps left on both arms wait until after the runs, and the report lists them as knowledge neither arm got. |
| B-9 | The runner and the report. | Done. Report tables 15, 17, 18 and 24, the go rule checks, the sample extraction, one section per run call and the second model's plan file all merged. The last branch merged at 02:07Z. |
| B-10 | Cleanup, one small branch per row. | In progress. In O7 the old B1 run scripts and their tests were deleted, since `pharma-bench run --plan` and the live bench script replace them, and so were the dead test stubs they used. The lint rows are still open. |
| C-1 | Re-score B1 with the new scorer. | Done. At 03:13Z its scoring step was run again offline at $0 with the fixed scorer, and no strict value or verdict changed. |
| C-2 | Check that federation works, and how fast. | Done |
| C-3 | Load the warehouses, deploy both layers, reset Aura, first live key check. | Done. The reload and the Aura reset passed, and the deploy counts as done on its four passed calls. The key check gave 35 pass, 4 slow and 9 fail. Seven get a name-case fix with their keys unchanged. Two waited on a data check (BLK-26), which passed at 23:38Z, so they keep their keys. No question is dropped. |
| C-4 | Dev pilot on the dev questions. | Done. All 24 pilot runs ended ok at 00:16Z, at $5.02 of the $15 cap. The go rules pass and only P3 fires, so no track stops. Its step note is in `docs/b2/steps.md`. Four slow questions were rewritten for speed with the same keys before C-5, and C-7 rechecked them. |
| C-5 | Seal the scored questions and record their hash. | Done. At 00:31Z it sealed 40 scored and 8 dev questions. At 02:11Z the pre-tag round resealed 39 scored and 8 dev questions, with CQ04 dropped, and the new hash in the audit log replaces the first one. At 03:43Z a second offline reseal added percent units to 10 rate facts, with the same question counts, and its hash replaces the 02:11Z one. The sealed reviewer's check of it passed at about 04:00Z. |
| C-6 | Coverage check. | Removed |
| C-7 | Final deploy and live key check. | Done. The deploy passed, and 46 of 48 key checks pass with none over 30 s. The four rewritten questions run in under 10 s. The two fails are the expected ones kept under BLK-26, so no question is dropped. Its step note is in `docs/b2/steps.md`. |
| C-8 | Leak scan, then the `b2-start` tag and manifest. | Done. The user gave the go at about 04:33Z, and the lead tagged `b2-start` on b2 e651856. The B2 manifest pins that tip and the second reseal's holdout hash. The tag is local only, and pushing it stays the user's. Its step note is in `docs/b2/steps.md`. The pre-tag review gate cleared at 04:14Z. The plan is `docs/plans/b2-pretag-review.md` on main, which the user approved at 01:33Z, and the findings are in `docs/plans/b2-pretag-findings.md` on main. The question round dropped CQ04 blind as a leak and reworded six questions with the same keys. The C-7 deploy repeat passed, and the live key check gave 45 of 47 with only the two expected fails. A second offline reseal added percent units to 10 rate facts, and the sealed reviewer's check of it passed at about 04:00Z as the final hash check. All four fix branches are on b2 with CI green, and toq has reviewed the last three. The metric view part of the score fix is cut to Later. The leak scan passed at 04:13Z: it hit only one cleared question and the dropped CQ04. The strict parse stays the headline score, and a relaxed parse rule is pre-registered for one $0 offline rescore after B2.b. Design slots O-23, O-24 and O-25 are filled. |
| C-9 | P0 check runs on the tag, one at a time. | Done. Started 04:33:58Z and ended 05:05Z. All 24 runs ended ok, at $4.57 of the $25 cap. Go rules G1 to G4 and G6 pass. Its step note is in `docs/b2/steps.md`. |
| C-10 | B2.a scored runs. | Done at 07:52Z. All 117 runs ended ok, at $21.95 of the $60 cap. Go rules G1, G2, G3 and G6 pass, and scoring found 0 unparsed facts and 0 unparsed SQL statements. Its step note is in `docs/b2/steps.md`. Its records were held in scratch while `docs/b2/` edits were denied from about 07:23Z, and they landed unchanged in catch-up commit e9b15c0 after the user lifted the deny at 07:55Z. daz gave the go at 05:18Z. Before it, one scored question was pre-registered out of the headline at b2 5663382. It still runs and is reported as its own row. The first start at 05:19:29Z was refused before any run, at $0, because the manifest tree check stopped on the untracked P0 results. That is BLK-32. daz resolved it with a local git exclude, with no commit and no tag move. The rerun started at 05:27:01Z: 117 runs, one worker, the $60 cap and a 6 h timeout. |
| C-11 | B2.b scored runs. | Done. The runs ended at 09:55Z: 117 of 117 ok, every one ending normally, at $21.68 of the $60 cap, with the same manifest hash as B2.a. B2.b is scored, and go rules G1, G2, G3 and G6 pass for both B2.a and B2.b. Scoring found 4 unparsed facts and 0 of 1397 unparsed SQL statements over both sections. The relaxed rescore was not run. It has no run path in the tagged code, so under daz's 10:16Z ruling, option (a), it is post-B2 backlog with no hand rescore, and the report gives the strict result only. The arm D query-history read the user approved at 08:05Z ran, and the audit reran at $0. It added 0 arm D violations. It was not adopted, because it also matched arm D's Genie statements to arm W and N runs under the same role. The final audit is the copy without the history. Its step note is in `docs/b2/steps.md`. It started 07:53:43Z on daz's 07:58Z go: 117 runs, one worker, the $60 cap and a 6 h timeout. |
| C-12 | Second model runs. | Done at 10:56:01Z. It started 10:14:35Z on `eval/plans/c12.yaml`. All 45 runs on claude-sonnet-5-5 ended ok, at $4.24 of the $20 cap: $1.35, $1.50 and $1.38 for sections s1 to s3, each under its $6.66 cap. The audit found 0 violations, and scoring found 0 unparsed facts and 0 of 288 unparsed SQL statements. Report table 18, a side comparison apart from the hypotheses, gives strict W 0.800, D 0.800 and N 0.800 on the second model. On the same 5 questions the main model gives W 0.800, D 0.800 and N 0.700. BLK-33 held s2 from 10:26:58Z to 10:28:56Z, until the C-12 results folder was added to the local git exclude. Its step note is in `docs/b2/steps.md`. |
| C-13 | Write-up. | Done at 11:21Z, b2 7531891. It started 10:56:01Z. daz ruled the B2 scores frozen at 10:58:03Z. Under scope ruling R10 the lead committed all 40 questions and keys to `docs/b2/questions/` and pushed them as b2 3ba062fc at 11:06:53Z: 50 files, whose folder hash matches the run manifest. The write-up is `docs/b2/write-up.md`. It carries the tagged report's 39-question tables as the code-of-record view and cites the 38-question headline in `docs/runs/b2-report.md` on main. quick's review fixes landed in 7531891. |
| C-14 | Hand-off: final SHA, audit log and the blocked list. | Done at 11:24Z. The hand-off is `docs/b2/handoff.md`, with quick's review fixes, at the final b2 SHA 7171d03, CI green. The lead ran `launch.py stop` at 11:27Z on daz's go. |

B2 is complete. The lead and the watcher are stopped. Merging `b2` into `main` is the user's step.

## 1. Current stage

- **Stage:** Stage O3 started 2026-11-28T05:23:59Z at b2 361ab55. Phase 3 is In progress, with Phase 4 beside it. B-4 authoring is on hold until daz's go and the re-pin of the author and key checker agent files.
- **Checkpoint:** The lead writes `stage-O3.md` about 5 hours after the start, so an estimate of about 10:24Z, and goes on. That checkpoint is the stage break for the merge step in section 5. The stage also ends when every track left waits on a `blocked.md` entry that needs daz. The lead then writes `runs-local/b2/stage-stop`, and the watcher sends `stage O3 done`.

## 2. Open branches and entries

| Branch or entry | State |
|---|---|
| `wp/s-scores` | Building, no tip yet. |
| `wp/l-metadata-graph` | Return check ok at 60421d6, CI 46116543611, in review. |
| `wp/r-bench-run` | Test ratio pass at 91c19e6, ruling 06:33Z, not pushed. |
| `wp/q-check-rerun` | Blocked on BLK-6 at 7ff0eea. CI is red only on the pinned duck import test. |
| `op/b2-scope` | WP-1 round 1 pushed at 7491cd3, approved, CI 46117059569 green. Round 2, Codex without ug, is building. toq's single pass comes after round 2. |
| BLK-5 | Codex authoring stopped on Databricks auth. ug is disabled, so the user chose to run Codex directly on the ChatGPT login, with `gpt-6-sol` at effort `high`, and logged the sealed `CODEX_HOME` in. It closes with round 2 of `op/b2-scope`. The lead does not rerun `briefs/author-1.md`. It writes a new Codex brief from the re-pinned text at the go. |
| BLK-6 | daz picks one. Choice (a) adds `"duck"` to `_ALLOWED_IMPORTS` in `tests/scripts/test_b2_duck.py` and re-pins it, perhaps with the WP-1 re-pin. WP-1 is already pushed, so choice (a) needs its own op/ branch or a new fix round on op/b2-scope. Choice (b) rules that the script must not import `duck`. |
| BLK-7 | The C-2 federation check was refused before any live call, so it is not a first live failure. `DATABRICKS_WAREHOUSE_ID` and `PHARMA_GENIE_SPACE_ID` are not set in the B2 worktree's env file. Answered 2026-11-28: daz created warehouse `581c0f2b3ff0030c` and Genie space `01f1eaf7c4f914bfb371ea48dd80df98` with the user's approval. Both IDs are in `SCRATCH/b2-live.env`, and op/b2-scope sets `PHARMA_ENV_FILE` to it at launch. After the merge, the lead runs the same command once more. Settings source: the kit refuses a `.env`, so `b2-live.env` and the shell that runs `launch.py start` are the only sources of settings for the lead. A later live step that needs another setting, such as the Aura values for arm N, needs that setting added to `b2-live.env` first. |

## 3. Gates

- **Stage stop:** On `stage <name> done`, read the marker, the stage report and `blocked.md`. Send the answers with the tmux block first, then run `next`. If the lead process is gone, run `next` first and send the answers right after it.
- **op/ merge rule:** daz merges `op/<name>` into `b2` in `KIT` and pushes `b2` only after olliz approves and CI is green. A bug that toq finds blocks the merge. A nit is fixed after the merge.
- **Pins:** The pin count prints `0`, which means all 31 pins say OK. A kit fix re-pins the changed files once. A pin mismatch on `start` or `setup` means stop, and re-pin only through runbook section 4.1.
- **CI waits:** `ci_wait` prints `green: run <id>, b2 at <sha>` and exits 0. olliz's subagent waits with `timeout 1800 gh run watch <id> --exit-status < /dev/null`. A recent `b2` run took about 4 minutes.
- **Caps:** The caps in `docs/b2/approval.md` are B1 re-score $100, raised from $6 by the user on 2026-11-28 at about 15:45Z, Dev pilot $15, P0 $25, B2.a $60, B2.b $60 and Second model $20. The reserve for one P0 rerun or one resume is $50. The total is $330. Codex spend sits outside the $330 cap. The approval.md rows change in the next kit fix. A cost past a cap or the used reserve needs the user. Each Codex run gets 2 attempts, and a third attempt is refused. A failed `codex login status` is an infra stop and uses no attempt, once round 2 of `op/b2-scope` merges.

## 4. Commands

Status and watch, from runbook 3.1:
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

Next, from runbook 4:
```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
/opt/homebrew/bin/timeout 120 uv run python scripts/b2/launch.py next < /dev/null
/opt/homebrew/bin/timeout 120 uv run python scripts/b2/launch.py status < /dev/null
```

Start, from runbook 2.2:
```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
/opt/homebrew/bin/timeout 120 uv run python scripts/b2/launch.py start < /dev/null
/opt/homebrew/bin/timeout 120 uv run python scripts/b2/launch.py status < /dev/null
```

A ruling to the lead, from runbook 5.3. Send it only while the lead is alive, and name the `blocked.md` entry.
```bash
/opt/homebrew/bin/tmux send-keys -t b2-lead -l "Operator: <your go or ruling, naming the blocked.md entry>" < /dev/null
/opt/homebrew/bin/tmux send-keys -t b2-lead Enter < /dev/null
```

The pins check and `ci_wait`, from runbook 1.2:
```bash
cd /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2
grep -E '^[0-9a-f]{64}  ' docs/b2/approval.md < /dev/null | shasum -a 256 -c - | grep -vc ': OK$'
/opt/homebrew/bin/timeout 3000 uv run python scripts/b2/ci_wait.py b2 "$(git -c gc.auto=0 rev-parse HEAD < /dev/null)" < /dev/null
```

## 5. Pending refinements work

- **WP-1:** olliz builds the kit fix `op/b2-scope` in a fresh SCRATCH worktree from `origin/b2`. Pushed at 7491cd3. The WP-1 review approved it. CI run 46117059569 is green. It next needs toq's single pass. Its acceptance is `grep -ci holdout` at 0 on the three author files, and the two agent file hashes match `approval.md:131-132`.
- **WP-2:** olliz writes `scope-1128.md` in SCRATCH. daz checks it against plan section 1 before it goes to the lead.
- **WP-3:** This sheet is WP-3. daz reads it, commits it on `main` and pushes with `git push origin main`.
- **Merge step:** The merge step runs at the next stage break and takes daz about 20 minutes:
  1. olliz reports that WP-1 has a green CI run and an approving review, and toq has finished its single pass.
  2. daz waits for a checkpoint where no builder, Codex run or CI wait is in flight, or for a real stage stop, then runs `launch.py stop`.
     **`launch.py stop`:** It kills `b2-lead` without waiting for running Codex runs or waits, so use it only while the lead waits on you.
  3. daz merges `op/b2-scope` into `b2` and pushes `b2`.
  4. daz runs `launch.py start` first. It checks the new pins and starts the watcher, and it must print "lead: started before ...", never "refused". `resume` and `next` do not check pins (`launch.py:299-310`, `:330`). daz then runs `resume`, or `next` if a stop marker exists. Before that, `status` must show the lead dead. Step 1's `stop` kills its tmux session (`launch.py:363-368`), so the fresh lead starts under the new kit and gets `PHARMA_ENV_FILE`. If the lead still shows alive, daz runs `stop` again. daz never runs `resume` or `next` over a live lead: `resume` refuses, and `next` would type into the old lead, which has no live env file.
     `start` does not restart a lead started before (`launch.py:287`). Use `resume` from runbook section 5.2, `/opt/homebrew/bin/timeout 120 uv run python scripts/b2/launch.py resume < /dev/null`. Send the step 5 message only after `status` shows the lead alive.
  5. daz sends the lead the ruling file and the B-4 go in one tmux message. Round 2 of `op/b2-scope` closes BLK-5, so the Codex half can start too.
