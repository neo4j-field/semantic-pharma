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
- 2026-11-28T14:16:52Z, 14:23:55Z, 14:40:48Z and 14:56:45Z notification idle_prompt: Claude is waiting for your input. Each time the lead was waiting on background builders, reviewers or CI. Informational, closed.
- 2026-11-28T16:37:32Z watcher: stall: `c1-rescore/c1-run.log` has no new line for 11 minutes. The operator answered at 16:41Z that this is a false alarm: the extract prints only when it finishes, and its rows grow in `c1-rescore/B1/extract.jsonl`. The run is in the operator's shell, so the lead takes no action. Closed 16:41:48Z.
- 2026-11-28T16:45:04Z notification idle_prompt: the lead was waiting on background CI and a review, with nothing runnable. No action needed.

## Open

### BLK-33 2026-11-29T10:26:58Z C-12 s2 cannot start: the c12 results trip the manifest tree check

**Resolved 2026-11-29T10:28:56Z** by the lead, on daz's ruling stamped 10:4xZ, option (a) as in BLK-32. daz appended `/eval/results/c12/` to the main checkout's `.git/info/exclude` as line 21, with no commit and no tag move. At 10:28:56Z, `git status --short --untracked-files=all` printed nothing in this tree. C-12 s2 started at once, under the $6.66 section cap. The stamp is later than the lead's `date -u` reading, so the receipt time stands.

**Hard limit:** This is the BLK-32 case again. The fix is a write in the main checkout's git dir, which the lead never makes.

**What happened:** C-12 section s1 ran on b2 3d09c2e and exited 0, with 15 of 15 runs ok for about $1.35 against the $6.66 section cap. It wrote `eval/results/c12/`, which is now untracked in this tree: `runs.jsonl`, 15 raw files and 15 transcripts. The BLK-32 exclude names only `/eval/results/p0/` and `/eval/results/b2/`. `_refuse_tree_changes` in `src/pharma_eval/agent/manifest.py` stops on any untracked file outside `docs/` that git does not ignore. So the next `pharma-bench run --plan eval/plans/c12.yaml` for s2 would exit 2 before any run. s1 passed because its folder did not exist yet. The lead did not start s2, so no attempt was used.

**Effect:** C-12 s2 and s3 wait. Scoring s1 goes on, because `pharma-score` runs no tree check.

**Needs from the operator:** Append `/eval/results/c12/` to the main checkout's `.git/info/exclude`, as in BLK-32 option (a). There is no commit and no tag move. The lead then checks that `git status --short --untracked-files=all eval/results` prints nothing and runs s2.

### BLK-31 2026-11-28T23:39:16Z No deployed governance compile for the arm D guard

**Closed 2026-11-28T23:43:11Z** by the lead, on the operator's answer below.

**Operator answer, 23:43:08Z, option (a):** daz ran `uv run pharma-dbx compile --manifest data/manifest.json --data data --out data/semantic/databricks` once in KIT. It touched local files only, cost $0 and exited 0. Now `data/semantic/databricks/sql/40_governance.sql` exists, and the lead saw it in this tree at 23:43:11Z. Its layer snapshot is `sha256:3e1b802b...d33da2`. That matches the committed `semantic/databricks/snapshot.json`, so it is the layer the C-3 deploy put on the bench warehouse. No layer source changed after the 20:31Z genie-title fix, and the deploy passed after that fix. The tracked tree is clean. The lead runs `bench.py pharma-bench run` on `eval/plans/pilot.yaml` once more, under the $15 cap. If the arm D guard finds that the live masks or filters disagree with the compile, that is a stop. A first live failure is a stop.

**Hard limit:** a missing setting at a live step. Under the BLK-28 ruling and the operator's 23:37:53Z ruling, it gets a new entry and no retry. The fix is also a command outside the lead's allowed shapes.

**What happened:** At 23:38Z on b2 1260d10, `bench.py pharma-bench manifest --plan eval/plans/pilot.yaml` exited 0. Then `bench.py pharma-bench run` with the same plan exited 2 with this message:
`config error: the deployed governance data/semantic/databricks/sql/40_governance.sql is missing. The arm D guard reads the deployed compile, not the hand-written one; run pharma-dbx compile --manifest data/manifest.json --data data --out data/semantic/databricks, or set governance_sql in harness.yaml.`

This tree has no `data/semantic/` folder. The folder is gitignored, and the O6 deploy ran from KIT. The check is `src/pharma_eval/agent/cli.py:230`. It runs before the Runner is built, so no model call, no question SQL and no run record happened, and the spend is $0 against the $15 cap. The pilot did not rerun. Its manifest from 23:38Z stays in place.

**What the lead needs:** One of these.
- (a) The operator runs `uv run pharma-dbx compile --manifest data/manifest.json --data data --out data/semantic/databricks < /dev/null` in this worktree, `~/projects/neo4j-field/semantic-pharma-b2`. Setup step 10 in `docs/runbooks/setup-databricks.md` says it touches local files only and costs $0. The output must match what the O6 deploy put on the bench warehouse, because the guard compares it with the live grants. Or the operator allows the lead to run that one command once. Then the operator writes a line here, and the lead runs `pharma-bench run` once more.
- (b) Another fix the operator names, such as `governance_sql` in `harness.yaml` pointing at KIT's deployed compile.

**Goes on meanwhile:** `r-go-rules`, which is offline and back for its return check.

### BLK-30 2026-11-28T23:33:40Z The role principals cannot use the bench warehouse

**Closed 2026-11-28T23:37:55Z** by the lead, on the operator's answer below.

**Operator answer, 23:37:53Z:** The user approved option (a). daz ran `pharma-infra databricks grants --yes` once from KIT, with `PHARMA_ENV_FILE` set to `b2-live.env` and no `DATABRICKS_` or `PHARMA_` variables in the shell. It exited 0. Its confirm line named warehouse 581c0f2b3ff0030c and Genie space 01f1eaf7c4f914bfb371ea48dd80df98. The four role groups got CAN_USE on the warehouse and CAN_RUN on the space, and the UC grants were reapplied. There were no legacy grants. The role check passed for all four roles, FIELD_SALES, COMP_ANALYST, MARKET_ACCESS and SUPPLY_PLANNER: each can open the Genie space. The lead reruns `ic_goal_members.py` once, and that rerun is the BLK-26 check. A false principal on any arm is a stop and a report, with no drop. If the check passes, the lead starts the C-4 dev pilot through `scripts/live/bench.py` under the $15 cap. A first live failure is a stop.

**Hard limit:** a live action not on the approved list. A fix is a permission grant on a warehouse.

**What happened:** At 23:33Z the lead reran `uv run python scripts/live/ic_goal_members.py < /dev/null` once on b2 2e46924, with CI green, after the BLK-29 answer. The script's own check passed: the endpoint is the bench warehouse 581c0f2b3ff0030c. Both principals then signed in, and the warehouse refused them:
- `FIELD_SALES pharma-sp-field-sales`: `databricks connect: RequestError: ... PERMISSION_DENIED: <hidden> is not authorized to use this SQL Endpoint.`
- `COMP_ANALYST pharma-sp-comp-analyst`: the same error.

No SQL ran, and the script exited 1. The keys work, because the error comes after the sign-in. This is the first live failure after BLK-29, so under the operator's 23:33:04Z ruling it is a stop. The C-4 pilot has not started. The arms run as these principals, so it would fail the same way.

**What the lead needs:** One of these.
- (a) The four role service principals, `pharma-sp-field-sales`, `pharma-sp-comp-analyst`, `pharma-sp-market-access` and `pharma-sp-supply-planner`, get CAN_USE on the bench warehouse 581c0f2b3ff0030c from the operator. Then the operator writes a line here, and the lead reruns the ic_goal check once and starts the pilot if it passes.
- (b) Another fix the operator names.

**Goes on meanwhile:** `r-go-rules`, which is offline.

 2026-11-28T21:55:50Z No role principal credentials in the live env

**Closed 2026-11-28T23:33:04Z** by the lead, on the operator's answer below.

**Operator answer, logged 2026-11-28T23:33:04Z:** At 23:32:47Z the user added the eight role principal keys to `b2-live.env`: `PHARMA_DBX_{FIELD_SALES,COMP_ANALYST,MARKET_ACCESS,SUPPLY_PLANNER}_CLIENT_{ID,SECRET}`. The operator checked the names only. There are 8 of them, the file is mode 600, `DATABRICKS_HTTP_PATH` is not set, and nothing else changed. The lead reruns `ic_goal_members.py` once. If it passes, the lead starts the C-4 dev pilot through `scripts/live/bench.py` under the $15 cap. BLK-26 comes due before C-5 as planned. A first live failure is a stop.

**Lead recheck, 2026-11-28T22:47:40Z:** The stage O7 kickoff came with no BLK-29 line. So the lead reran `uv run python scripts/live/ic_goal_members.py < /dev/null` once on b2 1d65200, with CI green. It refused again before it signed in: `credentials not set: PHARMA_DBX_FIELD_SALES_CLIENT_ID`. No SQL ran. BLK-29 is still open, and the lead does not try again until the operator writes here that the eight keys are in `b2-live.env`.

**Operator status, logged 2026-11-28T22:00:20Z:** It waits on the user to copy the eight `PHARMA_DBX` role keys into `b2-live.env`. The operator checked by name that this is the full missing list for the pilot. `bench.py` does not wait on it.

- **What happened:** The lead reran `uv run python scripts/live/ic_goal_members.py < /dev/null` once, at 21:54Z on b2 6fa892b, after the operator added `DATABRICKS_HOST`. It got past the host. Then it exited 1 before it signed in: `credentials not set: PHARMA_DBX_FIELD_SALES_CLIENT_ID`. No SQL ran. Under the operator's BLK-28 ruling, a missing setting found later gets this entry, with no retry.
- **Cause:** `eval/config/principals.yaml` names the Databricks key pair for each role principal: `PHARMA_DBX_<ROLE>_CLIENT_ID` and `PHARMA_DBX_<ROLE>_CLIENT_SECRET`. The live env does not have them. The C-3 key check never needed them, because it ran as the deploy profile, and that is the cause of BLK-26.
- **Same cause on the pilot:** Every pilot tool call runs as the question's role principal, so `pharma-bench run` needs these pairs too. It needs them for every role the 8 dev questions use, which is all four: FIELD_SALES, COMP_ANALYST, MARKET_ACCESS and SUPPLY_PLANNER. `harness.yaml` sets no `fabric.auth`, so the Fabric principal pairs are not needed, and Fabric signs in through the operator's az login.
- **Why it is a hard limit:** These are secrets.
- **Effect:**
  - The BLK-26 condition still cannot be checked.
  - The pilot cannot start once `bench.py` merges.
  - `bench.py` itself is being built, and it does not wait on this entry.
- **Needs from the operator:**
  - (a) Add the eight `PHARMA_DBX_<ROLE>_CLIENT_ID` and `PHARMA_DBX_<ROLE>_CLIENT_SECRET` keys for the four roles to `b2-live.env`. Then the lead reruns the ic_goal check once and starts the pilot after `bench.py` merges. The lead recommends (a).
  - (b) Another route.

### BLK-28 2026-11-28T21:52:56Z No `DATABRICKS_HOST` for the ic_goal check or the C-4 pilot

**Closed 2026-11-28T22:14:39Z** by the lead, on the operator's close rule. The ic_goal rerun ran at 21:54Z and `x-live-bench` merged at 22:14:39Z, with body hash `2cb9ca8a...397966` in the audit log. The rerun's next missing setting, the role principal keys, is BLK-29, and the pilot waits on it. The entry stays here in Open order, next to BLK-29 and BLK-26, which it explains.

**Operator ruling, logged 2026-11-28T21:55:50Z:** (a) plus (3). (a) is done: `DATABRICKS_HOST` is in `b2-live.env`, taken from the profile as the SDK normalises it, and it is the only key added. The lead reruns the ic_goal check once and briefs `scripts/live/bench.py` under the operator's five rules. It needs one reviewer and green CI, and its body hash goes in the audit log at merge. The pilot starts once it merges, under the $15 cap. A missing setting found later gets a new entry with no retry. BLK-28 closes when the ic_goal rerun has run and `bench.py` has merged. The rerun ran at 21:54Z and got past the host. It then stopped on the next missing setting, which is BLK-29.

**Lead correction, 2026-11-28T21:55:50Z:** The "Same cause on C-4" point below is wrong. `pharma-bench` and `pharma-score` do load the env file. Each `main` calls `load_settings` (`src/pharma_semantic/shared/cli_common.py:31-43`), and that calls `load_env`. C-1 failed only because the file had no `DATABRICKS_HOST`. With (a) in place, `pharma-bench` would read the settings file itself. `bench.py` is still built as ruled, because it adds the guard, the shared-warehouse refusal and the allowlist. The operator may drop it.

- **What happened:** At 21:51Z, on b2 e6545b1 with CI green, the lead ran `uv run python scripts/live/ic_goal_members.py < /dev/null` once. It exited 1 before it signed in, with `ic_goal check refused: environment variable DATABRICKS_HOST is not set`. No SQL ran and no warehouse was touched. It was not retried.
- **Cause:** The script loads `b2-live.env` through `Context.create`, which calls `load_env`. Then it reads the harness endpoint, and `eval/config/harness.yaml` names `host_env: DATABRICKS_HOST`. Per `docs/b2/approval.md`, `b2-live.env` holds the warehouse id, the Genie space id and `DATABRICKS_CONFIG_PROFILE`, but no host. The other live scripts take the host from the SDK profile through `ctx.workspace()`, so they never needed it.
- **Same cause on C-4:** `pharma-bench` and `pharma-score` never call `load_env`. They read `DATABRICKS_HOST`, `DATABRICKS_WAREHOUSE_ID`, `PHARMA_GENIE_SPACE_ID` and the Neo4j and Fabric settings from the shell env only, and the lead's launch env has none of them. So the pilot run and its scoring cannot run from the lead's session. This is BLK-17 again. Nothing has been spent.
- **Why it is a hard limit:** It is the secrets limit. The lead never reads the settings file, and no session holds credentials.
- **Effect:**
  - The BLK-26 condition cannot be checked yet. It is due before C-5 seals, so nothing waits on it now.
  - The C-4 pilot cannot start from the lead's session.
- **What goes on meanwhile:**
  - The `r-pilot-inputs` merge.
  - The lead's offline `question_set.py` run on the sealed area, which needs no settings.
  - Every offline track.
- **Needs from the operator:** One of these for the ic_goal check:
  - (a) Add `DATABRICKS_HOST` to `b2-live.env`. The script then reads it through `load_env`, with no code change, and its recorded hash `13dff0a8...affed` stays. The lead recommends (a).
  - (b) Run `uv run python scripts/live/ic_goal_members.py < /dev/null` in your own shell and send the two result lines.
- **Also needed from the operator:** One of these for the C-4 pilot and its scoring:
  - (1) Run the pilot in your own shell, as for C-1. The lead prepares the inputs and sends the exact commands: `pharma-bench manifest`, `pharma-bench run` with the $15 cap, and the four `pharma-score` steps. The lead then applies P1 to P8.
  - (2) Restart the lead with the settings that `pharma-bench` and `pharma-score` need already in its launch env. That is a change to the pinned launch setup.
  - (3) Approve one fixed live script, `scripts/live/bench.py`. It would call `pharma_settings.load_env()` and then hand its arguments to `pharma-bench run` or `pharma-score`, and it would need (a) as well. The lead would brief it, and its body would get a recorded hash. The lead recommends (3) with (a), because C-6 and the scored runs need the same path.

### BLK-27 2026-11-28T21:24:26Z Dev question CQ21 is slow on the live key check

**Closed 2026-11-28T21:30:14Z** on the operator's ruling, option (a). The pilot runs with all 8 dev questions. After the pilot, CQ21 goes back to its author for a faster query with the same key, and C-7 rechecks it. If it is still slow there, it is dropped, and the dev set of 7 stays above the floor of 6.

- **What happened:** The C-3 live key check on the fourth deploy run gave CQ21 a key that matches, but its slowest query took longer than the 30 s federation budget. CQ21 is one of the 8 dev questions.
- **Rule:** Design O-37 says a slow dev question is not rewritten and stops its track with one `blocked.md` entry. The operator's C-3 ruling keeps "slow questions go back to their authors as before" and starts C-4 now beside the fixes. So the lead starts the pilot with all 8 dev questions, CQ21 included, and does not rewrite CQ21 before the pilot.
- **Effect:** The pilot runs. CQ21 keeps its key. Only CQ21's fate waits on this entry. The dev set is 8, and no question has been dropped.
- **Needs from the operator:** Choose one, at any time before C-5 seals.
  - (a) After the pilot, send CQ21 back to its author for a faster query with the same key. It then gets the live key check again at C-7, and if it is still slow there it is dropped under ruling 4. The lead recommends (a), because the key already matches.
  - (b) Drop CQ21 now as a slow dev question. It is logged as dropped after the pilot, keeps its pilot result, and the dev set falls to 7.
  - (c) Give another route.

### BLK-26 2026-11-28T21:24:26Z CQ18 and GQ20 key mismatches share one cause: the ic_goal row filter

**Closed 2026-11-29T00:23:38Z.** The condition is met. The BLK-30 rerun of `scripts/live/ic_goal_members.py` at 23:38Z gave true for every arm principal, and the audit log entry for that time records the results.

**Operator ruling, logged 2026-11-28T21:30:14Z:** Option (ii). CQ18 and GQ20 keep their DuckDB keys, and C-7 does not drop them for the ic_goal row filter. Condition, before C-5 seals: for each question role principal the arms sign in as on these two questions, the lead runs `is_account_group_member` for the two groups, OR'd, as that principal, on the bench warehouse 581c0f2b3ff0030c only. It is read only, and each result goes in the audit log. If any arm principal gives false, the lead stops and reports here, with no drop. The roles are FIELD_SALES for CQ18 and COMP_ANALYST for GQ20. No fixed live script runs SQL as a role principal, so the lead briefs one read only live script, `x-ic-goal-members`. This entry stays open until both results are true.

- **What happened:** On the live key check, CQ18 and GQ20 gave keys on Databricks that differ from their DuckDB keys. Both are scored eval questions, and both read `core.ic_goal`.
- **Sort under the operator's ruling:** This is case (c). Two mismatches trace to the same live versus local difference on one table, so the lead does not drop them and stops their track here.
- **The lead's finding, from the code:** POL-IC-03 puts an allow-only row filter on `core.ic_goal` (`semantic/databricks/governance/40_governance.sql:16`). It passes rows only for members of `FIELD_SALES` or `COMP_ANALYST`. The arm runs sign in as the question role's principal (`src/pharma_eval/agent/config.py:236-309`), and the roles these two questions name are allowed. The live key check runs as the deploy profile's identity, and the lead has no sign that it is in either group. So the key check most likely saw filtered rows, and the arms most likely see the full table, as DuckDB does. If so, the local keys are right and the key check is what differs.
- **Effect:** CQ18 and GQ20 keep their keys and stay in the set for now. Nothing else waits on this entry. C-4 goes on with the dev set, which neither question is in.
- **Needs from the operator:** Choose one, before C-5 seals.
  - (i) Approve a branch that changes the merged live script body, so the key check runs a governed table's query as the question role's principal. That gives the live script a new recorded hash, and the C-7 recheck then tests these two keys.
  - (ii) Accept the two DuckDB keys as is, and rule that C-7 does not drop a question for this cause. The lead recommends (ii), because it needs no live change, and an arm D answer on these questions is scored against the full table either way.
  - (iii) Give another route.

### BLK-25 2026-11-28T20:49:07Z C-3 third attempt: the deploy passed, then the live key check could not start, because FABRIC_LAKEHOUSE_NAME is not set

**Closed 2026-11-28T21:24:26Z** on the operator's C-3 ruling. The four deploy calls passed, so the deploy counts as done, and there is no fifth deploy run. The key check fails are sorted in the audit log.

- **What happened:** b2 69751e8 was green, including the `x-genie-keep-title` merge. At 20:42:57Z, on the operator's BLK-24 go, the lead ran `uv run python scripts/live/deploy_layers.py < /dev/null` as the third attempt. The live script hash matched the recorded 4aa61e12.... All four deploy calls passed:
  - `--only build` and `--only metadata`;
  - `--section domains`, steps 301 to 307;
  - `--section genie`, step 364. It printed "Genie space updated" for the configured bench space id. So the no-title fix worked.
- **The failure:** The live key check then raised `KeyError: 'FABRIC_LAKEHOUSE_NAME'` at `src/pharma_infra/core/sql.py:33` in `fabric_sql`, called from `key_check` at `scripts/live/deploy_layers.py:193`. The script exited 1. No question was checked and no key-check log was written. The Databricks connection had opened and was closed with no query.
- **Cause, from the code:** `fabric_sql(env)` reads `env["FABRIC_LAKEHOUSE_NAME"]` with no default. Every other Fabric entry point first calls `ctx.default_env("FABRIC_LAKEHOUSE_NAME", DEFAULT_LAKEHOUSE)`, which falls back to `DEFAULT_NAMES.lakehouse`. `key_check` does not, and the B2 live env does not set the variable. The live-deploy tests fake `fabric_sql`, so they did not catch it. The lead did not read the env file.
- **Count:** Under the operator's ruling, a further failure is a stop. The lead does not rerun.
- **Effect:**
  - Databricks now holds the full deploy with no pages, and the Genie space holds the compiled `serialized_space` under its own bench title.
  - The live key check has not run, so BLK-21, BLK-23 and BLK-24 stay open. C-4 onward wait.
  - Track R goes on offline with `r-report-tail`.
- **Needs from the operator:** Choose one. Each is followed by a rerun of `deploy_layers.py`, which needs the operator's go. The rerun repeats the four deploy calls, which the BLK-23 and BLK-24 reviews showed are safe to repeat, then runs the key check.
  - (a) Add `FABRIC_LAKEHOUSE_NAME=<the B2 lakehouse name>` to `b2-live.env`. This needs no code change and keeps the recorded live script hash. The lead recommends (a).
  - (b) Approve a branch that changes the merged live script body. `key_check` would call `ctx.default_env("FABRIC_LAKEHOUSE_NAME", DEFAULT_LAKEHOUSE)` before it connects, as the other Fabric scripts do, with one test that runs `key_check` with the variable unset. The live script would get a new recorded hash. Under the lead persona, a change to a merged live body is a `blocked.md` entry, so it needs this go.
  - (c) Give another route.
- **Closing:** BLK-24, BLK-23 and BLK-21 close when the key check passes on the same deploy, as the operator ruled.
- **Operator ruling, logged 2026-11-28T20:52:12Z:** Option (a). The operator set `FABRIC_LAKEHOUSE_NAME` in `b2-live.env` to the default lakehouse, the one the reload verified. The file gained only that one name, and no code changed. The operator gave a go for one rerun of `deploy_layers.py`, and a further failure is a stop. BLK-25, BLK-24, BLK-23 and BLK-21 close when the key check passes. Option (b) goes on the kit Later list.

### BLK-24 2026-11-28T20:20:31Z C-3 deploy failed twice: the Genie space update hits AlreadyExists

**Closed 2026-11-28T21:24:26Z** on the operator's C-3 ruling: the four deploy calls passed.

- **What happened:** b2 9d5a64f was green, including Stage mypy. At 20:14:28Z the lead ran `uv run python scripts/live/deploy_layers.py < /dev/null` as the deploy's second and last attempt, with the four calls and no pages. The first three calls passed:
  - `--only build` and `--only metadata` ran steps 0 to 300;
  - `--section domains` ran steps 301 to 307.
- **The failure:** The fourth call, `--section genie`, failed at step 364, `POST /api/2.0/genie/spaces`. The error was `AlreadyExists [ALREADY_EXISTS]: Unable to update space [...]. Caused by Node named 'Pharma semantic layer.geniespace.json' already exists`. The script exited 1, and the live key check did not run.
- **Count:** This is the deploy's second real failure after BLK-23, so the stop rule fires. The lead does not rerun.
- **Cause, from the code:** `_upsert_genie` in `src/pharma_semantic/databricks/deploy_live.py:325-347` takes the space id from `PHARMA_GENIE_SPACE_ID` and calls `update_space` with `title="Pharma semantic layer"`, the default title. The plan uses the default resource names, so `strict_genie_target` is off and the title is not checked before the update. The error says the update would rename the space's workspace file to `Pharma semantic layer.geniespace.json`, and a node of that name already sits in the same folder. So the configured space has another title, and another object in its folder already holds the default title. The lead cannot tell which object that is without a live read outside the fixed scripts.
- **Effect:**
  - Databricks now holds the rerun's build, metadata and domains, which are steps 0 to 307 again.
  - The Genie space keeps its old serialized space, so the `l-gaps-both-d` Genie text is not live, and the live key check has not run.
  - No arm D run can start, so C-4 onward wait.
  - The offline tracks go on: Track R, the B-9 report tables, and Track X, the lint trackers.
- **Needs from the operator:** Choose one. Each is followed by a third deploy attempt, which needs the operator's go.
  - (a) Point `PHARMA_GENIE_SPACE_ID` in `b2-live.env` at the space that already holds the title "Pharma semantic layer" in that folder, if B2 may overwrite it.
  - (b) Rename or move the conflicting workspace node yourself, so the update can take the default title.
  - (c) Rule that the update leaves the title out. The lead then briefs one small branch so that `update_space` sends no `title`, with a test row, and the space keeps its own title. This changes deploy module code, not the live script body. The lead recommends (c), because it touches no other workspace object.
  - (d) Give another route.
- **BLK-21 and BLK-23:** The page owner refusal and the pages failure did not recur, because the pages no longer run. Both close when a deploy and its key check pass, as their rulings say.
- **Operator ruling, logged 2026-11-28T20:25:33Z:** Option (c). Read-only checks by the operator show that the configured space has its own bench title. The space that already holds the default title is B1's space on warehouse 1ad956697a680c71, so (a) and (b) are refused. The lead briefed `x-genie-keep-title`: the update sends no title, one test checks the whole request body, and a second test checks that the genie section targets only the configured space id. After the merge and a green CI run, the operator's go covers a third deploy attempt with the same four calls. A further failure is a stop. BLK-24, BLK-23 and BLK-21 close when that deploy and its key check pass.

### BLK-23 2026-11-28T19:41:37Z C-3 deploy failed at the knowledge pages: the feature is not enabled for the account

**Closed 2026-11-28T21:24:26Z** on the operator's C-3 ruling: the four deploy calls passed.

- **What happened:** The lead ran `uv run python scripts/live/deploy_layers.py < /dev/null` on b2 35ea75a, which is docs only on top of dc8517b, whose CI is green. The OpenSSL check and the warehouse checks passed, and the plan had 360 steps with `governance=direct`. Steps 0 to 307 ran:
  - the schemas and the reference loads;
  - the governance functions, the UC functions and the metric views;
  - the UC comments, the constraints, and the certification and policy tags;
  - the direct mask and row filter, the tag policies, the domain tags and the domains.
- **The failure:** Step 308, the first `POST /api/2.0/knowledge/pages`, failed with `PermissionDenied [PERMISSION_DENIED]: Knowledge pages are not enabled for this account.` The script exited 1. The Genie space steps after the pages and the live key check did not run.
- **Count:** It is the deploy's first real failure, because it made live calls. The page owner id was accepted, so the BLK-21 refusal is fixed. A rerun of the same body would fail at the same step and use the last attempt, so the lead does not rerun.
- **Why it is a hard limit:** Turning on an account feature is a live action that is not on the approved list. Skipping the pages needs a change to the deploy flow, which the merged live script body runs. The lead does not know whether B1's account had the feature on. B1 passed `PAGE_OWNER_ID` by hand, which suggests its deploy reached the pages.
- **Effect:**
  - Databricks now holds everything up to step 307, including the comments, tags, constraints, the mask and the row filter.
  - The 28 knowledge pages, the Genie space update and the live key check are missing.
  - No arm D run can start, so C-4 onward wait.
  - Every offline track goes on, including `l-gaps-both-d`, whose Genie text reaches Databricks at the next deploy.
- **Needs from the operator:** Choose one.
  - (a) Turn on knowledge pages for the account. Then tell the lead, and it reruns the deploy as its second and last attempt.
  - (b) Rule the knowledge pages out of B2's arm D. The lead then briefs a branch that leaves the `pages` section out of the live deploy, and reruns the deploy as its second attempt after the merge. The design's knowledge table may then need a line for what arm D loses.
  - (c) Give another route.
- **Operator ruling, logged 2026-11-28T19:46:17Z:** The operator chose option (b). B2 keeps the knowledge pages out of the live deploy, as B1 did, and there is no account change. B1 ran four deploy calls, `--only build`, `--only metadata`, `--section domains` and `--section genie`, so arm D keeps the knowledge it had in B1. The live script runs the same four calls and stops on the first nonzero exit, then runs the key check. No deploy module code changes. The lead briefed `wp/x-deploy-no-pages`. After it merges and b2 is green, the lead reruns the deploy as the second and last attempt. This entry and BLK-21 close when the deploy and its key check pass.

### BLK-22 2026-11-28T19:18:32Z The certifi bundle sha256 cannot be recorded: shasum on it is denied

**Closed 2026-11-28T19:19:23Z** on the operator's answer. The operator ran the hash in the b2 worktree at 19:20Z: certifi 2026.11.20, `.venv/lib/python3.13/site-packages/certifi/cacert.pem` sha256 `bb92c6ac31c92f4f553bffd6bf093db02c858c23e111b0b4df9bafa3fdbe00d1`. It is logged in the audit log. No allow rule is added.

- **What happened:** The 18:49Z option (a) ruling asks the lead to record the certifi version and the bundle sha256. `x-aura-certifi` merged at b2. The version is recorded: certifi 2026.11.20, from `uv.lock:303-304`. The lead's `shasum -a 256 .venv/lib/python3.13/site-packages/certifi/cacert.pem` was denied by the allow list, and so was the same call from the builder. Neither was retried.
- **Effect:** None on the work. The record is for traceability. The reset's second attempt goes ahead once b2 is green, because the ruling does not gate it on the hash. A TLS failure in the reset is still a stop.
- **Needs from the operator:** Run `! shasum -a 256 .venv/lib/python3.13/site-packages/certifi/cacert.pem` in the lead's worktree, or add an allow rule for it. The lead then logs the hash in the audit log and closes this entry.

### BLK-21 2026-11-28T19:00:46Z C-3 deploy refused: no source for PAGE_OWNER_ID

**Closed 2026-11-28T21:24:26Z** on the operator's C-3 ruling: the four deploy calls passed.

- **What happened:** After the reload passed, the lead ran `uv run python scripts/live/deploy_layers.py < /dev/null` on b2 e6579ca. The guard and the warehouse checks passed. Then `pharma-dbx deploy` refused before any deploy call: `pharma-dbx: live deploy needs --var PAGE_OWNER_ID=...`, then `deploy failed with exit code 2`. The script exited 1.
- **Cause:** The `pages` section's 28 knowledge pages set `owner_ids` to the `{{PAGE_OWNER_ID}}` placeholder (`src/pharma_semantic/databricks/pages.py:33`). `check_live` in `deploy.py` refuses while a placeholder is unfilled. `deploy_argv()` in `scripts/live/deploy_layers.py` passes no `--var`. `_deployment_vars` in `src/pharma_semantic/databricks/cli.py` fills `WAREHOUSE_ID`, `PARENT_PATH` and `GENIE_SPACE_ID` from env settings, but not `PAGE_OWNER_ID`. B1 passed it by hand, as the runbooks show.
- **Count:** Nothing was deployed and no live call was made. As with BLK-19, the lead does not count this refusal as the deploy's first real failure.
- **Lead ruling:** Branch `x-page-owner-env` adds `("PAGE_OWNER_ID", "PHARMA_PAGE_OWNER_ID")` to `_deployment_vars`, with a test row. That changes no live script body.
- **Effect:** The deploy and its live key check wait on this entry. No arm D run can start until the deploy has run.
- **Needs from the operator:** Set `PHARMA_PAGE_OWNER_ID` in `b2-live.env` to the Databricks principal id that owned B1's knowledge pages. Then tell the lead. The lead runs the deploy once `x-page-owner-env` has merged and the setting is in.
- **Operator ruling, logged 2026-11-28T19:06:07Z:** `PHARMA_PAGE_OWNER_ID` is now set in `b2-live.env`. It is the Databricks user id of the profile that runs the deploy. `x-page-owner-env` is approved as briefed, through review and CI. The lead runs `deploy_layers.py` once it merges, and closes BLK-21 when the deploy passes. The setting reaches the deploy without a lead restart: each live script reads the file named by `PHARMA_ENV_FILE` through `pharma_settings` when it runs, and the lead's session holds no copy of it.
- **Lead note, 2026-11-28T19:41:37Z:** `x-page-owner-env` and its test half merged. The deploy accepted the owner id and passed the refusal, then failed later at the pages POST for a different cause, BLK-23. This entry stays open until the deploy passes, as the ruling says.

### BLK-20 2026-11-28T18:28:12Z C-3 reload failed twice: the Fabric SQL driver cannot load OpenSSL

**Closed 2026-11-28T19:00:46Z** by the lead, as the operator ruled at 18:50Z. The plain reload passed. Its loads are `data/load-logs/databricks-20261128T185257Z.json` and `data/load-logs/fabric-20261128T185730Z.json`. Its verify is `verify-20261128T185958Z.json`, with 337 checks, 0 failed and 3 skipped as governed. Branch `x-openssl-check` adds the guard against a brew upgrade undoing the fix.

- **What happened:** The lead reran `uv run python scripts/live/reload_warehouses.py` on b2 6a03bc4, whose CI is green, after the fix `x-fabric-op-poll` merged. `pharma-load databricks` loaded 29 tables (`data/load-logs/databricks-20261128T182256Z.json`). `pharma-load fabric` loaded 14 tables and refreshed the SQL endpoint (`data/load-logs/fabric-20261128T182731Z.json`). Then `pharma-load verify` failed when it opened the Fabric SQL connection in `src/pharma_load/engines.py:135`: `mssql_python.exceptions.OperationalError: Driver Error: Client unable to establish connection; DDBC Error: [Microsoft]SSL Provider: [OpenSSL library could not be loaded, make sure OpenSSL 1.0, 1.1, or 3.0 is installed]`. The script exited 1.
- **Why it is a stop:** It is the reload step's second failure, after the 17:56Z failure on the Fabric operation poll. A live step that fails twice is a stop rule.
- **What the lead knows:** `mssql-python` is 1.18.0 in both the `b2` and `main` lock files, so the package did not change. The OpenSSL library the driver loads is a machine or environment matter, outside the repo. The lead's `ls` of the Homebrew OpenSSL folder was denied, so it did not look further.
- **Effect:** Both warehouses now hold the reloaded data, but the row counts are not verified. The Databricks comments, tags, constraints, masks and row filters are gone until the deploy runs. The deploy's live key check opens Fabric SQL through `fabric_sql` in `scripts/live/deploy_layers.py:184`, so it would hit the same error. The deploy therefore waits on this entry too. No arm D run can start until the deploy has run.
- **Aura reset, 2026-11-28T18:29:26Z:** The lead then ran `uv run python scripts/live/reset_aura.py`. The guard passed, the id file was read without printing the id, the scored settings loaded and the load plan was built. Then `driver.verify_connectivity()` in `src/pharma_semantic/neo4j/graph.py:67` failed on all 4 routing addresses: `ssl.SSLCertVerificationError: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: self-signed certificate in certificate chain`. The script exited 1. No connection was made, the identity gate never ran and nothing was wiped. BLK-18 stays open.
- **The lead's reading:** This is the reset's first real failure. The 17:13Z refusal on missing settings did not count. Both errors are TLS failures in this session's environment. A self-signed certificate in Aura's chain usually means a TLS-inspecting proxy sits on the path, and the uv Python does not trust its root. The lead does not retry the reset, because the same environment would fail it again and use its last attempt.
- **What goes on meanwhile:** Every offline track goes on.
- **Needs from the operator:**
  1. Fix TLS for the B2 launch env. Make OpenSSL 3 loadable by `mssql_python`, for example with `brew install openssl@3`. Also make the uv Python trust the certificate chain that Aura now presents, or remove whatever intercepts it. Or tell the lead what B1's shell had that this one lacks.
  2. Rule on the reload. Choose one:
     - (a) The lead runs the reload once more. That is a third attempt, so it needs your yes.
     - (b) You accept the two loads as done. The lead then goes on to the deploy, which runs the live key check on the reloaded data. There is no verify-only live script.
  3. Say when the reset may run again. It is the reset's second and last attempt under the stop rule.
- **Operator ruling, logged 2026-11-28T18:32:12Z:** The cause is the bundled `msodbcsql18`, from `mssql_python_odbc` 18.6.2.2. It loads libssl from `/opt/homebrew/opt/openssl/lib/`, which now points to openssl@4, and that holds only libssl.4. openssl@3 is still installed. daz reproduced the error offline against a fake TDS listener on 127.0.0.1. `DYLD_LIBRARY_PATH=/opt/homebrew/opt/openssl@3/lib` fixes it, and `DYLD_FALLBACK_LIBRARY_PATH` does not. The ruling is (a):
  - The lead runs the reload once more as `DYLD_LIBRARY_PATH=/opt/homebrew/opt/openssl@3/lib uv run python scripts/live/reload_warehouses.py < /dev/null`. This is the approved attempt with the fix.
  - The prefix goes straight on `uv run`, never on a `bash -c`, `sh` or `env` wrapper, because macOS strips `DYLD_*` through protected system binaries.
  - If the same OpenSSL error comes back, the lead checks that first. A failure for any other reason is a stop, and the lead logs it.
  - `deploy_layers.py` runs with the same prefix. `reset_aura.py` goes on as planned.
  - If the prefixed command is denied, the lead logs it here and waits.
  - Setting the variable in `launch.py` is a Later kit item. BLK-20 closes when the verify step passes.
- **Denied, 2026-11-28T18:32:37Z:** The lead ran `DYLD_LIBRARY_PATH=/opt/homebrew/opt/openssl@3/lib uv run python scripts/live/reload_warehouses.py < /dev/null` exactly as ruled, in the background. The `dontAsk` mode denied it, because no allow rule matches the `DYLD_LIBRARY_PATH=` prefix. Nothing ran. The lead did not retry it another way, and it waits, as the ruling says. **Needs from the operator:** Add allow rules for the two prefixed live commands, the reload and `deploy_layers.py`, or set the variable in the launch env. Then tell the lead.
- **Operator update, logged 2026-11-28T18:44:05Z:** Do not retry the reload, the deploy or the reset. Hold all three, and the offline tracks go on. The root causes were found offline.
  1. **Fabric:** The bundled `msodbcsql18` looks for libssl.3 only under `/opt/homebrew/opt/openssl/lib`, which is now openssl@4.
  2. **Aura:** `neo4j.io` now serves an SSL.com chain. Its root, SSL.com TLS RSA Root CA 2022, is missing from the macOS bundle `/private/etc/ssl/cert.pem` that the uv Python trusts. certifi has that root, and a TLS check of `console.neo4j.io` passes with it. This hits every arm N connection through `connect()` in `graph.py`, not only the reset.
  - **Fixes:** Both fixes need the user: a Homebrew symlink for (1), and certifi as a declared dependency for (2). daz is asking now. The lead builds no workaround meanwhile.
  - **Lead action:** The lead holds all three C-3 live steps. The prefixed reload denied at 18:32:37Z is not retried. BLK-20 stays open until the operator says the fixes are in.
- **Operator fix, logged 2026-11-28T18:50:40Z:** The user approved option (a). daz repointed `libssl.dylib` and `libcrypto.dylib` in the Homebrew openssl@4 lib folder to openssl@3. The Fabric driver now loads OpenSSL with no prefix, and daz checked that offline, also through `/bin/zsh`. The operator approved one more reload as plain `uv run python scripts/live/reload_warehouses.py < /dev/null`, with no DYLD prefix. The same OpenSSL error is a stop, and so is any other failure. Then the deploy runs as planned. BLK-20 closes when verify passes. The lead started the reload at 18:50:40Z.
- **Operator update, logged 2026-11-28T18:49:23Z:** The symlink did not work, because the driver loads the unversioned `libssl.dylib`. daz is getting the user a new choice. The reload and the deploy stay on hold. The Aura reset leaves BLK-20 and goes on under BLK-18 after `wp/x-aura-certifi` merges.
- **Lead note:** The ruling covers the OpenSSL error. The reset's certificate chain error came from Python's own TLS, not from the ODBC driver, so the prefix may not fix it. The lead runs the reset after the deploy, as planned, as its second attempt. If it fails the same way, the reset stops here for the operator, and nothing is wiped.

### BLK-19 2026-11-28T17:13:08Z C-3 live steps refused: the live env lacks the load and Neo4j settings (closed, kept here to keep the order)

**Closed 2026-11-28T17:53:52Z** by the lead, on the answer stamped 17:53Z below. C-3 resumes in order: the reload, the deploy with its live key check, then the reset.

- **What happened:** The lead ran `uv run python scripts/live/reload_warehouses.py` on b2 587e6f4. The guard passed, and the configured warehouse is the benchmark warehouse, not the shared one. Then `pharma-load databricks` exited 2 with `error: missing environment variables: PHARMA_STAGING_VOLUME_PATH`, and the script stopped with exit 1. The Fabric load and the verify step never ran. The lead never reads or names the env file.
- **Effect:** Nothing was loaded or written. The Databricks step opened a session and closed it before any upload. As with BLK-7, the lead does not count this as the first failure of a live step. The reload and the deploy with its live key check wait, because the key check must run on the reloaded data.
- **What goes on meanwhile:** The Aura reset does not read the warehouses, so the lead runs `reset_aura.py` now, which can close BLK-18. Every offline track goes on, including `l-gaps-arm-d`.
- **Needs from the operator:** Set `PHARMA_STAGING_VOLUME_PATH` in the B2 worktree's env file, as `/Volumes/<data catalog>/staging/parquet`, the path that `pharma-infra databricks catalogs create` made. Please also check the other `pharma-load` settings in `ENV_VARS` in `src/pharma_load/config.py`, mainly the four `FABRIC_*` ones, because the Fabric step has not run yet. Then tell the lead, and it runs the same command once more.
- **Aura reset, 2026-11-28T17:13:44Z:** The lead ran `uv run python scripts/live/reset_aura.py`. The guard passed and the id file was read, without printing the id. Then `Neo4jSettings.from_env` for the scored instance raised `missing environment variables: NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD`, and the script exited 1 with a traceback. No connection was made, the identity gate never ran and nothing was wiped. BLK-18 stays open, because its gate has not run yet.
- **Also needs from the operator:** Set `NEO4J_URI`, `NEO4J_USERNAME` and `NEO4J_PASSWORD` for the scored Aura instance in the same env file, unprefixed, the names `src/pharma_semantic/neo4j/config.py` reads when `PHARMA_NEO4J_INSTANCE` is `scored`. `NEO4J_DATABASE` is optional. Then the lead runs the reload, the deploy and the reset in that order.
- **C-3 is Blocked on this entry.** No C-3 live step can run until the settings exist.
- **Answer stamped 17:15Z, logged 17:15:44Z (daz to lead):** The user writes `b2-live.env`, as with BLK-7. The settings are logged as a user question in section 8 of the main checkout's `b2-refinements.md`. C-3 live steps stay blocked. The lead does not retry the reload, the deploy or the reset until told that all nine settings are in: `PHARMA_STAGING_VOLUME_PATH`, the four `FABRIC_*` names, and `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD` and `NEO4J_DATABASE`. Then it runs them in order: reload, deploy, reset. Every offline track goes on.
- **Answer stamped 17:53Z, logged 17:53:52Z (daz to lead):** The user wrote the nine settings into `b2-live.env`, mode 600. They point at the same catalog, Fabric workspace and Aura instance 1 that B1 used. daz checked the names only. `b2-live.env` stays the settings source, through `PHARMA_ENV_FILE`. Close BLK-19 and run C-3 in order: the reload, the deploy with its live key check, then the reset. If the reset's identity gate refuses, stop, log it and wipe nothing. Each live step's first real failure counts as usual. Close BLK-18 when the gate passes.

### BLK-18 2026-11-28T16:23:54Z C-3 Aura reset: the expected Aura id is not recorded where a script can read it

- **What happened:** The `x-live-ops` builder found that no setting holds the `db.info()` id that the reset's identity gate must match. The runbook `docs/runbooks/neo4j-aura.md` records the ids only through operator steps that read `.env`. The B1 id file sits in the main checkout, which B2 does not use.
- **Why it is a hard limit:** Recording the id needs the Aura credentials, which is the secrets limit. The lead never reads them.
- **Lead ruling meanwhile:** `reset_aura.py` reads the bare id from the one-line file `~/projects/neo4j-field/semantic-pharma-b2-scratch/aura-b2.id`, and refuses before any connection when it is missing or empty. Branch `x-live-aura` builds that now, so the build does not wait.
- **Effect:** The Aura reset at C-3 cannot run until the file exists. The rest of C-3 can go on.
- **Closed 2026-11-28T19:23:50Z:** The reset's second attempt ran on b2 fbc0fbc, whose CI is green, after `x-aura-certifi` merged. TLS to Aura passed through the certifi bundle. The script read the id file, and its identity gate matched the scored instance. It ran 134 statements and wrote snapshot `7a1434a6e6dfa0e63b96b60579a1ba1d16ad8e5c9991d7bcf58608cee359ec6a` to `semantic/neo4j/snapshot/layer.cypher`. It exited 0. No id was printed or logged.
- **Needs from the operator:** Write the bare `db.info()` id of the scored Aura instance, and nothing else, to that file. Or give a different source for it.
- **Operator answer, stamped 16:26Z, logged 16:27:03Z:** The file exists, mode 600. It holds one line, the id of scored Aura instance 1 that B1 used, copied from B1's id file recorded 2026-11-26. The id is secret: it is never printed, logged or put in an error. BLK-18 closes when `x-live-aura` merges and reads it. If the first reset's identity gate refuses it, the lead stops the reset, logs it and wipes nothing.
- **Lead follow-up:** `run_reset` printed the database id and `check_identity` put both ids in its error. `x-live-aura` rule 6 now removes both, so the script never shows the id.
- **Operator update, logged 2026-11-28T18:44:05Z:** The reset's 18:29:26Z failure is a missing root certificate. `neo4j.io` now serves an SSL.com chain whose root, SSL.com TLS RSA Root CA 2022, is not in the macOS bundle the uv Python trusts. certifi has the root. The fix is certifi as a declared dependency, and the user must approve it. It is logged in full on BLK-20. The reset is held, with no retry and no workaround. The identity gate has still not run, so BLK-18 stays open.
- **Operator ruling, logged 2026-11-28T18:49:23Z:** The user approved option (a): declare certifi in `pyproject.toml`. It is already in `uv.lock` at 2026.11.20, so no version changes. `connect()` in `graph.py` then trusts the certifi bundle, with a test, on a small branch through the usual review and CI. B1's rules from `docs/aura-certificate.md` in the main checkout hold:
  - never use `neo4j+ssc`, and never turn off certificate checks;
  - record the certifi version and the bundle sha256;
  - a TLS failure in a scored run is a stop.
  After the branch merges, the lead runs `reset_aura.py` as its second attempt.
- **Lead action, 2026-11-28T18:49:23Z:** The Read tool was denied on `docs/aura-certificate.md` in the main checkout, under dontAsk. The lead did not retry it another way. The brief carries the rules the operator gave. The lead briefed `wp/x-aura-certifi` and narrowed `l-gaps-both-n`'s paths so `graph.py` has one owner. B2's run manifest has no backend line, so the lead records the certifi version and the bundle sha256 in the audit log at the merge. A manifest backend line goes under Later.
- **Lead note, 2026-11-28T16:58:28Z:** `x-live-aura` merged at b2 40bff9a. The script reads the id file only when it runs, so BLK-18 closes at the first C-3 reset, once its identity gate passes.

## Closed

### BLK-32 2026-11-29T05:20:49Z B2.a refused at start: the P0 results trip the manifest tree check

**Resolved 2026-11-29T05:27:01Z** by the lead, on daz's ruling stamped 05:33Z, option (a), settled with toq. daz appended `/eval/results/p0/` and `/eval/results/b2/` to the main checkout's `.git/info/exclude`. There was no commit and no tag move. At 05:27:01Z, `git status --short --untracked-files=all eval/results` printed nothing in this tree. The lead runs `pharma-bench run --plan eval/plans/b2.yaml` once more under the $60 cap. P0 is skipped, and C-10 B2.a runs.

**What happened:** At 05:19:29Z the lead ran `bench.py pharma-bench run --plan eval/plans/b2.yaml` on b2 a40a4fb. It exited 2 before any run and spent $0, with `config error: manifest stop: eval/results/p0/audit.jsonl differs from commit e651856…`. The stop is in `_refuse_tree_changes` in `src/pharma_eval/agent/manifest.py`. That check stops on any untracked file outside `docs/` that git does not ignore.

**Why:** The runner writes each phase to `eval/results/<phase>/`, so B2 writes `eval/results/p0/` and `eval/results/b2/`. `.gitignore` at the tag covers only `/eval/results/b2-*/`, which matched the pilot folder `b2-pilot` but matches neither of these. P0 started before its folder existed, so it passed. Every later `run` meets the P0 files, which hold question text. B2.b would meet the B2.a files the same way. The guard is right, and the ignore line has a gap.

**Why the lead could not fix it:** A `.gitignore` line on b2 would differ from the tag and trip the same check, and nothing outside `docs/` changes after the tag. A local exclude goes in this worktree's git common dir, which is the main checkout's `.git`, and the lead never writes in the main checkout. Moving the tag is not the lead's call.

**Options given:** (a) the local exclude, recommended and chosen. (b) a `.gitignore` kit fix with a new tag and manifest. (c) moving `eval/results/p0` out of the tree, which does not work.

### BLK-17 2026-11-28T16:20:59Z C-1 extract: the lead's session has no Databricks settings

**Closed 2026-11-28T16:53:41Z** by the lead, on the operator's message stamped 16:50Z. The agreement table is `docs/b2/c1-rescore.md`.

- **Run audit:**
  - The operator ran C-1, and the lead did not.
  - The settings file was given by path only, as `PHARMA_ENV_FILE`, and nobody read it.
  - The extractor is `system.ai.claude-opus-5-5` from `eval/config/harness.yaml`, and its `llm` block matches B1 `RUN_SHA` c7a0e7b.
  - The four commands ran from the kit, and each ended with `< /dev/null`:
    1. extract, with `--schemas eval/b1_schemas --max-calls 180`, ran from 16:25:49Z to 16:49:48Z and exited 0. It extracted 180 runs and none failed, which used all 180 of the run limit. It made 199 calls, because 19 runs needed a second call.
    2. audit exited 0. It audited 180 runs and found 33 violations.
    3. scores exited 0, with 180 rows in `scores.csv`.
    4. report exited 2, with a config error: `eval/b1_schemas/H1.yaml` lacks the B2 tags `author`, `hop_count`, `platforms`, `skill`, `tool_shaped` and `w_answerable`.
- **Step 4 ruling, operator with toq, stamped 16:50Z:** The B2 report is skipped for B1. No B2 tags are added to B1's old schemas, because that would make up labels. No new model call is made.
- **The 33 violations:** They are governance rule hits in B1's own runs, with source `agent`, on 19 of the 180 rows. They are kept. Separately, 12 rows with facts the extractor could not read are marked in the table.

- **What happened:** At 16:20:59Z the lead ran `uv run pharma-score extract --results-dir ~/projects/neo4j-field/semantic-pharma-b2-scratch/c1-rescore/B1 --schemas eval/b1_schemas --max-calls 180 < /dev/null`. It exited 2 before its first call with `Config error: environment variable DATABRICKS_HOST is not set`. No gateway call was made, so nothing was spent. The lead did not retry it another way.
- **Why it is a hard limit:** By design no credentials are in reach of a session, and the lead never reads the settings files. Giving the extract its Databricks settings is the secrets limit.
- **Effect:** C-1 cannot run. O-24, the measured spreads, waits on it. audit, scores and report follow extract, so they wait too.
- **What goes on meanwhile:** Every other track. The C-3 live script bodies are being built in `x-live-ops`.
- **Needs from the operator:** One of these:
  1. The operator runs the four `pharma-score` steps on `c1-rescore/B1/` in their own shell, with `--max-calls 180` on extract, under the $100 cap. The lead then reads the outputs and writes the agreement table.
  2. The operator starts the lead with the Databricks settings `pharma-score` needs already in its launch env, and the lead runs C-1 as written.
  3. A ruling for a fixed live script that loads those settings the way the other live scripts do. The lead would brief it, and it needs its body approved.
- **Operator answer, stamped 16:24Z, logged 16:25:13Z:** Option 1. The operator runs the four `pharma-score` steps on `c1-rescore/B1` in their own shell from about 16:35Z, under the $100 cap with `--max-calls 180`. The lead does not run `pharma-score` and does not touch `c1-rescore/B1` while they run. When the operator says the outputs are ready, the lead writes the agreement table and closes BLK-17.

### BLK-16 2026-11-28T16:17:39Z C-1 B1 re-score: no writable copy of the input

**Closed 2026-11-28T16:20:59Z** by the lead, on the operator answer stamped 16:20Z. Option 1 is done: `c1-rescore/B1/` holds a writable copy of all 365 input files, identical to `c1-input/B1` by `diff -rq`. `c1-input/B1` stays read only. C-1 extract started at 16:20:59Z.

- **What happened:** Each `pharma-score` step (extract, audit, scores, report) writes into its `--results-dir`. The BLK-12 input folder `~/projects/neo4j-field/semantic-pharma-b2-scratch/c1-input/B1/` is read only. At 15:58Z the lead's `cp -R c1-input/B1 c1-rescore/B1` was denied, and the lead did not retry it another way. `c1-rescore/` is still empty at 16:17Z. The allow list is a pinned setup file, so the lead does not add a copy rule.
- **Effect:** C-1 cannot start. O-24, the measured spreads, waits on it.
- **What goes on meanwhile:** Every other track. C-3 waits only on the live script bodies in `x-live-ops` and `x-live-deploy`.
- **Needs from the operator:** One of these:
  1. A copy of the 365 input files at `~/projects/neo4j-field/semantic-pharma-b2-scratch/c1-rescore/B1/`.
  2. A ruling that names another writable folder holding that copy.
- **Then:** The lead runs `uv run pharma-score extract --results-dir <copy> --schemas eval/b1_schemas --max-calls 180 < /dev/null`, then audit, scores and report, under the $100 cap.

## Closed

### BLK-9 2026-11-28T08:06:37Z Leak scan (R12): no allow rule to run it

**Closed 2026-11-28T16:04Z** by the lead, on the operator ruling stamped 15:54Z. The kit fix `op/b2-leakscan` merged on origin/b2 as e5575f2, and the lead's tree took it by fast-forward. The lead ran the leak scan once. Its ruling is on the board.

- **What happened:** R12 says the lead runs the new leak scan at the tag. It lands as `scripts/b2/leak_scan.py` on `wp/s-leak-scan`, run as `uv run python scripts/b2/leak_scan.py --schemas <folder> < /dev/null`. `.claude/settings.json` allows only the fixed `scripts/b2/` scripts. The guard's fixed script list at `.claude/hooks/guard_rules.py:195` also leaves it out. Both are pinned setup files, so the lead does not edit them.
- **Effect:** Nothing is blocked now. The branch builds and merges as normal. Without the rule, the scan cannot run at the tag, and the tag waits on it.
- **What goes on meanwhile:** Every track.
- **Needs from the operator:** Add `Bash(uv run python scripts/b2/leak_scan.py *)` to the allow list, and `leak_scan` to the guard's fixed script list, in the next kit fix before the tag.
- **Operator answer, 2026-11-28T08:16Z:** The operator is taking the allow rule and the guard list entry to the user. They go in the next kit fix before the tag, so work goes on. The entry stays open until that kit fix lands.
- **Operator answer, stamped 2026-11-28T15:30Z:** olliz adds the `leak_scan` allow rule and pin in the kit fix `op/b2-leakscan`. This entry closes when that kit fix merges.

### BLK-12 2026-11-28T09:10:52Z C-1 B1 re-score: no allow rule runs the scoring commands

**Closed 2026-11-28T16:04Z** by the lead, on the operator ruling stamped 15:54Z. The kit fix e5575f2 adds the `pharma-score` allow rules. C-1 runs under the $100 cap with `--max-calls 180`. It still needs a writable copy of the input, which the board tracks.

- **What happened:** B-6 merged at b2 a5258d4, so the B1 answer schemas in `eval/b1_schemas/` and the new scorer exist. The re-score of B1's 180 runs needs the `pharma-score extract`, `audit`, `scores` and `report` commands, with `--schemas eval/b1_schemas`. The extract step makes 180 gateway calls, under the $6 cap. `.claude/settings.json` allows only `uv run pharma-bench run *`. No allow rule or fixed script in `scripts/live/` runs `pharma-score`. The settings file is pinned, so the lead does not edit it.
- **Also open:** The lead does not know which folder holds B1's 180 run records, and it may not write in the main checkout. The agreement table between the old grader and the new scorer (design report item 17) needs the B1 grader scores beside the new scores.
- **Effect:** C-1 cannot start. O-24 (the measured spreads) waits on it.
- **What goes on meanwhile:** Every offline track, and C-3 once its inputs exist.
- **Needs from the operator:**
  1. An allow rule for the four `pharma-score` commands, or a fixed C-1 script to brief.
  2. The B1 results folder to read, and a folder in scratch for the re-score output.
- **Operator answer, stamped 2026-11-28T15:30Z:** Approved, with a $6 cap. olliz adds allow rules for `pharma-score extract`, `audit`, `scores` and `report` in the kit fix `op/b2-leakscan`. The lead waits for that merge, then runs C-1.
  - **Input, read only:** `~/projects/neo4j-field/semantic-pharma-b2-scratch/c1-input/B1/`, a copy of the 180 B1 records and transcripts, 365 files.
  - **Output:** `~/projects/neo4j-field/semantic-pharma-b2-scratch/c1-rescore/`.
  - This entry closes when the kit fix merges.

### BLK-15 2026-11-28T15:23:06Z The BLK-11 exception cannot pass the pinned fast check or CI

**Closed 2026-11-28T15:27:59Z** by the lead, on the operator rulings stamped 15:50Z and 15:55Z. The kit fix `op/b2-leakscan` turns the test-line ratchet into a warning. Ruling (2) of 15:55Z says no payback is owed until B2.b ends, and a fix branch may grow the count by the size of its own new tests. `l-knowledge-parity` resumes when that kit fix merges. The board tracks the balance.

- **What happened:** The operator allowed a one-time +144 semantic test lines on `wp/l-knowledge-parity` (BLK-11). The line budget ratchet in `scripts/b2/fast_checks.py` is pinned in `docs/b2/approval.md` and has no exception path. The CI checks job runs the same script (`.github/workflows/b2.yml:71`). So the branch would fail its local fast check, its CI run and the `b2` run after the merge.
- **Effect:** `l-knowledge-parity` stays parked at b0fd3a9, unpushed, with its worktree kept, until the kit fix merges.

### BLK-14 2026-11-28T11:01:25Z The Docker daemon is not running

**Closed 2026-11-28T15:23:06Z** by the lead, on the operator answer below. The lead checked `docker ps`, which shows no containers, and sent the `x-neo4j-load` builder "docker up".

- **What happened:** `docker ps` exited 1: it could not connect to the OrbStack socket. B1 is done, so Docker tests may run, one container at a time. Proposal section 6 makes a load on the Docker test instance a merge condition of the Neo4j model row (`x-neo4j-load`, rule 6 of its brief).
- **Effect:** `x-neo4j-load` builds and runs CI now. Its merge waits for the Docker run.
- **Needs from the operator:** Start the Docker daemon (OrbStack) and tell the lead.
- **Operator answer, stamped 2026-11-28T15:30Z:** OrbStack is up, and `docker ps` shows no containers. Run the Docker test with one container at a time, and stop it when done.

### BLK-13 2026-11-28T11:01:25Z B-10 "Databricks build output" row needs a change to the merged C-2 script body

**Closed 2026-11-28T15:23:06Z** by the lead, on the operator answer below, option 3. The lead briefs the row to drop only `sql/` and `deploy_plan.json`.

- **What happened:** Proposal section 6 says to commit none of `semantic/databricks/sql/`, `metric_views/` or `deploy_plan.json`. `scripts/live/federation_check.py:74` reads the committed metric view YAML from `semantic/databricks/metric_views/`. Its body merged under review for C-2 (`c-federation-check`, b2 00d28f3). A later change to a merged live script body is a `blocked.md` entry, not a merge.
- **Also found:** `src/pharma_eval/agent/governance_check.py` and the `scoring/auditor.py` docstring read `sql/40_governance.sql`. The "Databricks governance" row moved that file first. `scripts/runs/databricks-layer-*.sh` read `deploy_plan.json`. They are replaced by the Track R runner rows of B-10.
- **Needs from the operator:** Pick one of three options.
- **Operator answer, stamped 2026-11-28T15:30Z:** Keep `semantic/databricks/metric_views/` committed. Drop only `sql/` and `deploy_plan.json` from git. `federation_check.py` is not changed.

### BLK-11 2026-11-28T09:04:23Z B-8 knowledge parity test cannot fit the semantic test budget

**Closed 2026-11-28T15:23:06Z** by the lead, on the operator answer below, option 1. The pinned fast check has no way to apply the exception, so the branch waits on BLK-15.

- **What happened:** `wp/l-knowledge-parity` (B-8 part 1) is at b0fd3a9, not pushed. Its item-level parity test passes locally (223 passed). The fast check fails on the line budget: semantic tests 9906 to 10050 (+144), against a budget of 3450. Under the ratchet the count must not rise. The builder deleted the two `test_compile.py` tests that the new test fully covers and found no other test whose check is fully made elsewhere.
- **Findings so far:** 25 open gap pairs. No item goes on `not_expressible.yaml`, so every gap is a layer fix.
  - **Missing on both arms:** `concept_relationships`, `join_paths`, `platforms`, `roles`, `standards`, `teams`, and four `warehouse_metadata` tables (account, call_act, call_plan, territory).
  - **Missing on arm D only:** `concepts`, `data_products` and `reports`.
  - **Missing on arm N only:** `semantic_models` and the sandbox `table_status` rows.
- **Needs from the operator:** Pick one of three options.
- **Operator answer, stamped 2026-11-28T15:30Z:** A one-time exception to the semantic test ratchet, +144 lines, on `l-knowledge-parity` only. Each later layer fix branch must be net negative on semantic tests until the 144 is paid back. The lead tracks the balance on the board.

### BLK-10 2026-11-28T08:14:48Z Codex read check FLAGGED after authoring run 1

**Closed 2026-11-28T15:23:06Z** by the lead, on the operator answer below. B-4 goes on with the generator change.

- **What happened:** The Codex authoring run (author mode, brief `briefs/author-2.md`, started 08:03:03Z) exited 0, so the question validator passed on the GPT half. Then `scripts/b2/codex-readcheck.sh < /dev/null` exited 1 with `FLAGGED: 2 reads in 225 files`. Both flagged lines say `names .env`: the 01:03Z session file under `codex-home/sessions/` and the run log `codex-logs/author-20261128T080303Z.jsonl`. The lead did not open, grep or cat either log.
- **Effect:** The GPT half paused, and the generator change, both keying runs and the rest of B-4 waited.
- **Needs from the operator:** Say whether the GPT half from this run stands, and whether the 01:03Z session file stays in the sealed area.
- **Operator answer, stamped 2026-11-28T15:30Z:** Accept the GPT half of authoring run 1 as it stands. The 01:03Z session file stays in the sealed area. Do not open either log. Go on with B-4: the generator change, both keying runs and the rest.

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
