# B2 blocked

One entry per question, block or stop. Each new line of `runs-local/b2/watcher.log` is copied here.

## Watcher log

- 2026-11-27T21:56:08Z watcher: started. Informational, closed.
- 2026-11-27T21:56:09Z watcher: B1 done: phase check ALL PASS, wrote the B1 done marker. Informational, closed.
- 2026-11-27T21:56:09Z watcher: the lead is starting under ug, pid 95975, so no resume. Informational, closed.
- 2026-11-27T22:06:46Z notification idle_prompt: Claude is waiting for your input. The lead was waiting on background builders and CI. Informational, closed.
- 2026-11-27T22:14:44Z notification idle_prompt: Claude is waiting for your input. The lead was waiting on the b2-design builder. Informational, closed.
- 2026-11-27T22:18:12Z notification idle_prompt: Claude is waiting for your input. The lead was waiting on CI before the stage stop. Informational, closed.
- 2026-11-27T22:21:22Z watcher: stage O1 done. Informational, closed.
- 2026-11-27T23:39:55Z watcher: started. Informational, closed.
- 2026-11-27T23:39:55Z watcher: stage O1 done. Informational, closed.
- 2026-11-27T23:43:40Z, 23:59:07Z, 2026-11-28T00:08:04Z, 00:15:58Z and 01:13:14Z notification idle_prompt: Claude is waiting for your input. Each time the lead was waiting on background builders, reviewers or CI. Informational, closed.
- 2026-11-28T04:05:29Z watcher: stage O2 done. Informational, closed.
- 2026-11-28T05:23:23Z watcher: started, then stage O2 done. Informational, closed.
- 2026-11-28T06:14:31Z codex-run author: ug auth-token failed before the run, an infra stop; no attempt used. The operator renews Databricks auth, then the lead runs it again. Was BLK-5, closed 07:58:29Z.

## Open

### BLK-9 2026-11-28T08:06:37Z Leak scan (R12): no allow rule to run it

- **What happened:** R12 says the lead runs the new leak scan at the tag. It lands as `scripts/b2/leak_scan.py` on `wp/s-leak-scan`, run as `uv run python scripts/b2/leak_scan.py --schemas <folder> < /dev/null`. `.claude/settings.json` allows only the fixed `scripts/b2/` scripts. The guard's fixed script list at `.claude/hooks/guard_rules.py:195` also leaves it out. Both are pinned setup files, so the lead does not edit them.
- **Effect:** Nothing is blocked now. The branch builds and merges as normal. Without the rule, the scan cannot run at the tag, and the tag waits on it.
- **What goes on meanwhile:** Every track.
- **Needs from the operator:** Add `Bash(uv run python scripts/b2/leak_scan.py *)` to the allow list, and `leak_scan` to the guard's fixed script list, in the next kit fix before the tag.
- **Operator answer, 2026-11-28T08:16Z:** The operator is taking the allow rule and the guard list entry to the user. They go in the next kit fix before the tag, so work goes on. The entry stays open until that kit fix lands.

### BLK-10 2026-11-28T08:14:48Z Codex read check FLAGGED after authoring run 1

- **What happened:** The Codex authoring run (author mode, brief `briefs/author-2.md`, started 08:03:03Z) exited 0, so the question validator passed on the GPT half. Then `scripts/b2/codex-readcheck.sh < /dev/null` exited 1 with `FLAGGED: 2 reads in 225 files`. Both flagged lines say `names .env`:
  - `semantic-pharma-b2-sealed/codex-home/sessions/2026/11/28/rollout-2026-11-28T01-03-05-01a2212d-e2cc-7502-869d-18625cd799fb.jsonl`. Its time, 01:03Z, is before this run, so it may be an older Codex session.
  - `semantic-pharma-b2-sealed/codex-logs/author-20261128T080303Z.jsonl`, the log of this run.
- **What the lead did not do:** The lead did not open, grep or cat either log, because they hold question text. It does not know whether Codex read a `.env` file or only named one.
- **Effect:** The GPT half pauses. The lead starts no Codex run, does not use the GPT half's files for trap notes or keying, and copies no GPT question text into the key checker's inbox until the operator answers. Authoring run 1 is counted as used: attempt 1 of 2, exit 0.
- **What goes on meanwhile:** The Claude author, every offline track and the C-2 rerun.
- **Update, 2026-11-28T09:23:39Z:** The Claude half is done, with the validator OK and 19 trap notes. The one generator change, both keying runs and the rest of B-4 now wait on this entry.
- **Needs from the operator:** Check both logs for what was read and whether any secret value appears in them. Then say whether the GPT half from this run stands, or whether it is set aside and authoring runs again on the retry attempt. Say also whether the old 01:03Z session file should stay in the sealed area.

### BLK-11 2026-11-28T09:04:23Z B-8 knowledge parity test cannot fit the semantic test budget

- **What happened:** `wp/l-knowledge-parity` (B-8 part 1) is at b0fd3a9, not pushed. Its item-level parity test passes locally (223 passed). The fast check fails on the line budget: semantic tests 9906 to 10050 (+144), against a budget of 3450. Under the ratchet the count must not rise.
  - The new test is 161 Python lines. Ruling 2 moved its open gap pairs and text field table to a YAML data file, which saved no net Python lines.
  - The builder deleted the two `test_compile.py` tests that the new test fully covers. It found no other test in the semantic test folders whose check is fully made elsewhere. The near misses are `test_every_reference_set_is_loaded_or_served`, `test_each_table_doc_carries_the_text_of_its_policies` and `test_domain_ids_and_page_names_are_rfc_1034_labels`.
  - The lead's rulings bar deleting the protected tests (`live_deploy/`, `test_integration_docker.py`, both `test_arm_neutral_text.py`, the certified query tests) and any test whose check nothing else makes.
- **Findings so far:** 25 open gap pairs. No item goes on `not_expressible.yaml`, so every gap is a layer fix.
  - **Missing on both arms:** `concept_relationships`, `join_paths`, `platforms`, `roles`, `standards`, `teams`, and four `warehouse_metadata` tables (account, call_act, call_plan, territory).
  - **Missing on arm D only:** `concepts`, `data_products` and `reports`.
  - **Missing on arm N only:** `semantic_models` and the sandbox `table_status` rows.
- **Effect:** `l-knowledge-parity` parks unpushed, with its worktree kept. The Track L layer fix branches that clear the open gaps wait on it. B-8 stays open.
- **What goes on meanwhile:** Tracks S, R, Q and X, and the other Track L work that does not need the parity test.
- **Needs from the operator:** Pick one.
  1. A one-time exception to the ratchet for this branch, +144 semantic test lines. The later layer fix branches pay it back, each net negative on semantic tests.
  2. A ruling that allows deleting tests whose checks the new test makes in part, with each loss named in the report.
  3. Another way to pay the 144 lines.

### BLK-12 2026-11-28T09:10:52Z C-1 B1 re-score: no allow rule runs the scoring commands

- **What happened:** B-6 merged at b2 a5258d4, so the B1 answer schemas in `eval/b1_schemas/` and the new scorer exist. The re-score of B1's 180 runs needs the `pharma-score extract`, `audit`, `scores` and `report` commands, with `--schemas eval/b1_schemas`. The extract step makes 180 gateway calls, under the $6 cap. `.claude/settings.json` allows only `uv run pharma-bench run *`. No allow rule or fixed script in `scripts/live/` runs `pharma-score`. The settings file is pinned, so the lead does not edit it.
- **Also open:** The lead does not know which folder holds B1's 180 run records, and it may not write in the main checkout. The agreement table between the old grader and the new scorer (design report item 17) needs the B1 grader scores beside the new scores.
- **Effect:** C-1 cannot start. O-24 (the measured spreads) waits on it.
- **What goes on meanwhile:** Every offline track, and C-3 once its inputs exist.
- **Needs from the operator:**
  1. An allow rule for the four `pharma-score` commands, or a fixed C-1 script to brief.
  2. The B1 results folder to read, and a folder in scratch for the re-score output.

### BLK-13 2026-11-28T11:01:25Z B-10 "Databricks build output" row needs a change to the merged C-2 script body

- **What happened:** Proposal section 6 says to commit none of `semantic/databricks/sql/`, `metric_views/` or `deploy_plan.json`. `scripts/live/federation_check.py:74` reads the committed metric view YAML from `semantic/databricks/metric_views/`. Its body merged under review for C-2 (`c-federation-check`, b2 00d28f3). A later change to a merged live script body is a `blocked.md` entry, not a merge.
- **Also found:** `src/pharma_eval/agent/governance_check.py` and the `scoring/auditor.py` docstring read `sql/40_governance.sql`. The "Databricks governance" row (hand-written `.sql` files) moves that file first, so the lead now orders that row before this one. `scripts/runs/databricks-layer-*.sh` read `deploy_plan.json`. They are replaced by the Track R runner rows of B-10.
- **Effect:** This row waits. The `deploy_layers.py` body for C-3 waits on it too, because a later change to the deploy command would change that merged body. C-3 also waits on B-4 (BLK-10), so no runnable work waits on this entry alone.
- **What goes on meanwhile:** The Neo4j model row (`x-neo4j-load`), the Databricks governance row, and every other track.
- **Needs from the operator:** Pick one.
  1. Allow this row to point `federation_check.py` at a compile written to scratch, with the new body's hash in the audit log.
  2. Rule that C-2 is done and `federation_check.py` is not run again, so the row may leave its body as is.
  3. Keep `metric_views/` committed and drop only `sql/` and `deploy_plan.json` from git.

### BLK-14 2026-11-28T11:01:25Z The Docker daemon is not running

- **What happened:** `docker ps` exited 1: it could not connect to the OrbStack socket. B1 is done, so Docker tests may run, one container at a time. Proposal section 6 makes a load on the Docker test instance a merge condition of the Neo4j model row (`x-neo4j-load`, rule 6 of its brief).
- **Effect:** `x-neo4j-load` builds and runs CI now. Its merge waits for the Docker run.
- **What goes on meanwhile:** Every track. The lead does not start Docker.
- **Needs from the operator:** Start the Docker daemon (OrbStack) and tell the lead. The lead then checks `docker ps`, sends the builder "docker up" and merges after the Docker test passes.

## Closed

### BLK-8 2026-11-28T08:00:31Z C-2 federation check: the Genie space is not found

- **What happened:** `uv run python scripts/live/federation_check.py < /dev/null` at b2 af6e9ce exited 1. It printed "federation check could not sign in: Space with id 01f1eaf7c4f914bfb371ea48dd80df98 not found". The error comes from the read-only checks before any work, at `scripts/live/federation_check.py:366-371`. Sign-in passed. The warehouse check passed, or it would have failed first. Then `genie.get_space` did not find the space.
- **Effect:** No warehouse query and no Genie question ran, so the lead does not count this as the first failure of a live step. C-2 waited. C-3 waits on C-2 anyway.
- **Operator answer, 2026-11-28T08:16Z:** The operator settings file named no Databricks profile, so the check signed in with the default profile, which is a different workspace. The warehouse step only checks when `DATABRICKS_WAREHOUSE_NAME` is set, so it passed without finding the warehouse. The operator added `DATABRICKS_CONFIG_PROFILE=azure-rk-knight` to the settings file. The operator checked, read only, that on that profile the space `01f1eaf7c4f914bfb371ea48dd80df98` exists and runs on `581c0f2b3ff0030c` (pharma-b2-bench). The lead runs the same command once more. If it fails again, the lead logs a new BLK and does not retry.

**Operator answer for BLK-5, BLK-6 and BLK-7, 2026-11-28T07:58Z:** The kit merge is done. `op/b2-scope` at 08a129a merged into b2 as f1a5c35. (1) Codex now runs directly on the operator's ChatGPT login with gpt-6-sol at effort high. No ug and no Databricks auth are in its path. (2) The lead's environment now has `PHARMA_ENV_FILE` pointing at the operator settings file. That file holds `DATABRICKS_WAREHOUSE_ID`, the benchmark warehouse `581c0f2b3ff0030c`, and `PHARMA_GENIE_SPACE_ID` `01f1eaf7c4f914bfb371ea48dd80df98`. (3) `duck` is allowed in the import list of `tests/scripts/test_b2_duck.py`. The ruling file `docs/b2/inputs/scope-1128/scope-1128.md` is committed unchanged on b2.

### BLK-5 2026-11-28T06:14:32Z Codex authoring stopped on Databricks auth

**Closed 2026-11-28T07:58:29Z** by the lead, on the operator answer above, point (1). The lead writes a new Codex brief from the re-pinned text for the B-4 go.

- **What happened:** `scripts/b2/codex-run.sh author` with the sealed brief `briefs/author-1.md` exited 5. The script's auth check failed before the run started, so Codex never ran. The watcher log line is copied above.
- **Effect:** It is an infra stop. It used no attempt and does not start the Claude fallback. The GPT half is paused. The Claude half, started in the same turn, goes on. Keying waits on both halves, the trap notes and the generator change, so it was not runnable yet anyway.
- **What goes on meanwhile:** The Claude question author, every builder track and every review.
- **Needs from the operator:** Renew the Databricks auth that `ug auth-token` uses. Then the lead runs the same brief again. It still has 2 attempts.
- **Hold, 2026-11-28T06:16:33Z:** The operator put B-4 authoring on hold until a go and a re-pin of the author agent files. So the lead does not rerun `briefs/author-1.md` after the auth renewal. It writes a new Codex brief from the re-pinned text when the go comes.

### BLK-6 2026-11-28T06:29:55Z q-check-rerun needs a pinned kit test to allow `import duck`

**Closed 2026-11-28T07:58:29Z** by the lead, on the operator answer above, point (3), option (a). The q-check-rerun builder merges b2 and CI runs again.

- **What happened:** The `q-check-rerun` brief asks `scripts/b2/check_questions.py` to load the data through `duck.py`, so the script now has `import duck`. The kit test `tests/scripts/test_b2_duck.py` pins the script's imports to `duckdb`, `sqlglot`, `pydantic` and `yaml`, so CI run 46116468722 is red on that one test. The test is a pinned setup file (approval record, line 150, and the deny rule on `tests/scripts/test_b2_*.py`). The lead's 06:29:10Z ruling that opened it to the builder was wrong and is withdrawn. Only the operator can change and re-pin it.
- **Effect:** `wp/q-check-rerun` at `7ff0eea` waits. It passes the fast check, and every other test is green. Rerun mode is needed only for the trap rerun before keying, which the B-4 hold already stops, so no runnable work waits on it.
- **What goes on meanwhile:** Every other track.
- **Needs from the operator:** One choice. (a) Add `"duck"` to `_ALLOWED_IMPORTS` in `tests/scripts/test_b2_duck.py` and re-pin it, perhaps with the pending agent file re-pin. In the author view, `duck.py` sits beside the script. (b) Rule that the script must not import `duck`. Then the lead re-briefs the branch to read the parquet files with `duckdb` directly.

### BLK-7 2026-11-28T06:33:53Z C-2 federation check refused: two settings are missing

**Closed 2026-11-28T07:58:29Z** by the lead, on the operator answer above, point (2). The lead runs the same command once more.

- **What happened:** `uv run python scripts/live/federation_check.py` at b2 00d28f3 exited 1 before any live call. The settings loader reported that `DATABRICKS_WAREHOUSE_ID` and `PHARMA_GENIE_SPACE_ID` are not set in the B2 worktree's env file. The lead never reads or names that file.
- **Effect:** No warehouse query or Genie call ran, so the lead does not count this as the first failure of a live step. C-2 waits. C-3 waits on C-2 anyway.
- **What goes on meanwhile:** Every offline track.
- **Needs from the operator:** Set both variables in the B2 worktree's env file. Use the benchmark warehouse, never `1ad956697a680c71`, and the Genie space bound to it. Then tell the lead, and it runs the same command once more.

### BLK-2 2026-11-28T00:30:50Z No session can edit `.pre-commit-config.yaml`

**Closed 2026-11-28T05:23:59Z** by the lead, on the operator's ruling after stage O2. The fix is on `b2` in f967407, merged at 361ab55. The lead confirmed that `.pre-commit-config.yaml` lines 68 and 70 now name only `check_ruff_baseline.py` and `check_mypy_overrides.py`.

- **What happened:** The `x-record-azure-fixtures` builder's Edit of `.pre-commit-config.yaml` in its own worktree was denied in dontAsk mode. The file is not pinned in `docs/b2/approval.md`, and no deny rule or hook names it. So the denial most likely comes from Claude Code's built-in protection of files that run code. The builder did not try another way.
- **What is left:** Two lines of the `mypy-scripts` hook still name the deleted `scripts/record_azure_fixtures.py`:
  - line 68 should become `entry: uv run --locked mypy --strict scripts/check_ruff_baseline.py scripts/check_mypy_overrides.py`;
  - line 70 should become `files: ^scripts/(check_ruff_baseline|check_mypy_overrides)\.py$`.
  CI does not run that hook, so CI stays green. A local `pre-commit run mypy-scripts` fails on the missing file until the edit is made.
- **Ruling:** The deletions merge without the config change. Brief rules 2 and 3 are cut down to the files a session can edit, and the config lines wait here.
- **Needs from the operator:** Make the two-line edit on `b2` or `main`, or allow sessions to edit the file. Nothing else waits on it.

### BLK-3 2026-11-28T00:39:55Z The `pharma-bench` command needs two `pyproject.toml` lines that the fence refuses

**Closed 2026-11-28T05:23:59Z** by the lead, on the operator's ruling after stage O2. The fix is on `b2` in f967407, merged at 361ab55. `pyproject.toml` line 41 now holds `pharma-bench = "pharma_eval.bench:main"`. The `eval-layers` contract lists `(bench)` as an optional top layer, so the last Track R branch can add `src/pharma_eval/bench.py`.

- **What happened:** Proposal section 6 names one command, `pharma-bench run --plan eval/plans/b2.yaml`, and the allow list has `Bash(uv run pharma-bench run *)`. `pyproject.toml` has no `pharma-bench` entry point. The scope fence in the pinned `scripts/b2/fast_checks.py` lets a branch change `pyproject.toml` only by removing lines. The `eval-layers` import contract is exhaustive, so a new top-level module in `pharma_eval` also needs a line there.
- **What is needed:** Two lines in `pyproject.toml`:
  - under `[project.scripts]`: `pharma-bench = "pharma_eval.bench:main"`;
  - in the `eval-layers` contract: `layers = ["bench", "scoring", "agent", "questions", "records", "holdout_key"]`. The runner calls the scorer at each section end, so it sits above `scoring`.
- **What goes on meanwhile:** Track R builds the plan model, the run order, resume, the caps and the infra limit inside `pharma_eval.agent`, tested directly. Only the last R branch, the `pharma-bench` command and its section loop in `src/pharma_eval/bench.py`, waits on this entry.
- **Needs from the operator:** Add the two lines on `b2` and re-pin if needed, or allow a branch to add them. Then the lead briefs the last R branch.

### BLK-4 2026-11-28T01:46:41Z A builder cannot delete its own untracked probe file

**Closed 2026-11-28T01:52:56Z** by the lead, after the operator deleted the file. The lead confirmed it is gone. Operator ruling: keep the no-probe-files rule; builders still cannot remove untracked files. Every later brief says so.

**Ruling replaced 2026-11-28T05:23:59Z**, after stage O2. The fix in b58dada, merged at 361ab55, lets a builder remove its own untracked files. Probe files are allowed, but the builder deletes them before the fast check. Every later brief says so.

- **What happened:** The `l-certified-sql` builder made an untracked test file, `tests/pharma_semantic_databricks/test_zz_probe.py`, in its own worktree `~/projects/neo4j-field/semantic-pharma-b2-wp/agent-a000e074cc50a3827`, to try sqlglot because open `uv run python` is blocked. `rm` of that file was denied in dontAsk mode. The builder did not try another way, and the lead does not delete it for the builder.
- **Effect:** The file makes `git status --porcelain` dirty, so that worktree's fast check cannot report `tree: clean` and `CLEAN`. The file is never committed, so the pushed tip and its CI run do not include it.
- **Ruling meanwhile:** The builder finishes, commits by path, pushes and waits for CI. The branch's local return check waits on this entry. Builders are told to make no probe files in their worktrees from now on.
- **Known gap:** Builders can create files they cannot delete. A setup change to allow `rm` of an untracked file inside a builder's own worktree, or a different route for probes, is the operator's call.
- **Needs from the operator:** Delete that one file, then the builder reruns the fast check. Or allow builders to remove their own untracked files.

### BLK-1 2026-11-27T22:10:39Z Builders cannot run git in their worktrees

**Closed 2026-11-27T23:40:50Z** by the lead, after the operator's fix in `61a28b0` and re-approval in `bc289f9`. Fresh builders started with the same briefs. The plan's Phase 1 Notes record the new worktree route.


- **What happened:** The `x-record-azure-fixtures` and `x-sqlglot-guard-harness` builders were denied every git command. The denied forms were `cd <worktree> && git status` and `cd <worktree> && git rm <two files>`. `cd <worktree> && grep ...`, `ls` and `wc` run. `.claude/settings.json` allows `Bash(cd *)`, `Bash(git status)` and `Bash(git rm *)`, and the guard hook printed no "Blocked by" message. So the denial most likely comes from Claude Code's built-in check, which treats `cd` followed by `git` in one command as needing approval. `dontAsk` turns that into a denial.
- **Why there is no way round it:** The builder agent file says to begin every call with `cd <worktree> && `. A subagent's `cd` does not carry over to its next Bash call. `CLAUDE.md` forbids `git -C`. A bare `git` in a subagent runs in the lead's worktree. The rules say a denied command is never retried another way. So the lead did not try other shapes and does not run git for the builders.
- **Gap in Phase 1:** The smoke test ran the brief's command shapes from the main session, where `cd` carries over. It did not run `cd <worktree> && git ...` from a subagent.
- **What stops:** Every builder branch, so Phase 2 (b2-design and the X deletions) and every Phase 3 track. Track Q needs B-3, which is a builder branch. Nothing is runnable.
- **State:** Both deletion branches are still at `89eb39f`, nothing committed or pushed. The `x-sqlglot-guard-harness` worktree holds one uncommitted edit to `langgraph.md` line 325. The `b2-design` builder hit the same denial on `cd <worktree> && git status` and `git add`. Its edits to `docs/b2/design.md`, about 28 lines, sit uncommitted in its worktree, and the branch is still at `89eb39f`. It notes that `cd <worktree> && uv run ...` is needed too, for the fast check.
- **Needs from the operator:** A fix to a pinned setup file and a re-approval. Possible fixes:
  - Allow the compound form in the permission setup, if Claude Code lets a rule cover it.
  - Change the builder and reviewer agent files, and the lead's start of a subagent, so git runs without a `cd` in the same command.
  - Start each builder with its worktree as its working folder.
  - Some other route the operator picks.
  After the fix, the lead resends the same briefs to the same builders.
- **Operator answer, 2026-11-27:** Fixed by starting each builder and reviewer in its own worktree. A smoke test with dontAsk subagents proved the route.
  - The `builder` and `reviewer` agent files now set `isolation: worktree`. A new WorktreeCreate hook, `.claude/hooks/make_worktree.py`, makes each subagent's worktree at `~/projects/neo4j-field/semantic-pharma-b2-wp/agent-<id>`, detached at the `b2` tip. Every call of that subagent starts there, so it runs plain git with no `cd` and no `git -C`.
  - A builder's first git step is `git switch -c wp/<name>`. A reviewer runs `git switch --detach <sha>`, and the guard allows only that one git write for it. The guard blocks any builder or reviewer call from outside its own worktree.
  - `scripts/b2/worktree.py` no longer has a `builder` mode. Lead step 2 now only checks that `wp/<name>` does not exist yet. Step 8 removes the builder's worktree and each reviewer's worktree, because Claude Code never removes a worktree the hook made.
  - The plan's text on builder worktrees, `worktree.py builder` and `cd <worktree>` is now out of date. The lead updates it.
  - The three old worktrees and their local branches are removed. The branches were never pushed. Their uncommitted diffs are saved in `~/projects/neo4j-field/semantic-pharma-b2-scratch/blk1-saved/`. The `b2-design` diff holds the design doc edits, and the `x-sqlglot-guard-harness` diff holds the `langgraph.md` edit.
  - Start fresh builders for `b2-design`, `x-record-azure-fixtures` and `x-sqlglot-guard-harness` with the same briefs. The old builders cannot be resumed, because their working folder is the lead's worktree. Then close this entry.
