# Freeze record: B1

Template by doq, version 15. sem1 ruled that it goes in the repo as `docs/freeze/TEMPLATE.md`, so the start tag `b1-start-2026-11-26` pins it. Any later version is a new commit after the tag, with its own review. The operator fills it after a clean pilot and before MB1. The operator fills the Blocks table from the B1 log after `benchmark-phase.sh` with `PHASE=B1` ends. PILOT.md has the same fields, without the Blocks table. Every `<...>` is a value to fill. No value in this file may be a secret, an Aura URI, a host, a user or a password.

- **Run commit:** The harness runs from main commit `<full sha>` (`<short sha>`, "<subject>"). The command `git -C <run tree> rev-parse HEAD` printed it.
- **Start tag:** The commit of tag `b1-start-2026-11-26` is `<full sha>`. It equals the run commit. The command `git -C <run tree> rev-parse 'refs/tags/b1-start-2026-11-26^{commit}'` printed it.
- **Ruling:** sem1 ruled on 2026-11-25 that the pilot and B1 run from the merged main tip. `docs/freeze/B1-slice.md` stays as the B1S slice record. B1S scores are not pooled with B1.
- **Grader:** The grader pin is 2df17b6, ported into main as `<sha>`. The flags check passed for `grade --max-calls` and `grade --run-id`, and for `--key`, `--holdout-key` and `--questions` on both `grade` and `scores`. It also passed for `holdout-audit --before-report`.
  - **Scrubber fix:** The "ported into main as `<sha>`" value must be the commit that has the Scrubber.load env-catalog fix. If that commit is not the run commit, this line names both commits.
- **Key and question files:** The sha256 hashes from `inputs.sha256` are `<hash>` for `eval/golden/golden_answers.json`, `<hash>` for `eval/golden/holdout_answers.json`, `<hash>` for `eval/questions/questions.yaml` and `<hash>` for `eval/questions/holdout.yaml`. Only the hashes are recorded. Block 1 also writes them to `docs/freeze/B1.inputs.sha256`. Blocks 1 to 5 check that file with `shasum -a 256 -c` before grading and scoring. Blocks 2 to 5 and every resume also check it at the block start.
- **Arm D hash:** The arm D hash is `sha256:<hash>`. The check is `jq -r .layer_snapshot semantic/databricks/snapshot.json` at the run commit.
- **Arm D deploy:** The arm D redeploy ran from commit `<full sha>`, which equals the run commit and the start tag commit. `APPROVED_REDEPLOY_SHA` was `<full sha>`, from the user's dry-run dialog. The user approved the live deploy in a second dialog, after fab2 showed `delta.txt` and the dry-run result. Its log is `<scratch path>/redeploy/log.txt`, with sha256 `<hash>`. The sha256 of `deploy.out` is `<hash>`. The deploy ran as four calls, `--only build`, `--only metadata`, `--section domains` and `--section genie`, so pages stayed out. `pharma-dbx validate` ran: `<yes or no>`, from the delta report. `PHARMA_GENIE_SPACE_ID` was set before the deploy. `deploy.out` had no created Genie line. The live Genie part after the deploy matched the committed part. `deploy.out`, `deploy.err`, `dry-run.out`, `compile.out` and `grants.out` stay in scratch.
- **Manifest:** `MAIN_DATA` is `<absolute path>`. The sha256 of `$MAIN_DATA/manifest.json` is `<hash>`, and it equals `MANIFEST_SHA` from the dry-run dialog. Its `manifest_hash` is `f9650b5adcc4da9a63370820957fe2004717757728872e69ad968fe9317698f1`.
- **Compile check:** The redeploy's compile gave `layer_snapshot` `sha256:<hash>` and Genie part `<hash>`. Both equal the committed `semantic/databricks/snapshot.json` at the run commit.
- **Delta report:** The report is `<scratch path>/redeploy/delta.txt`, with sha256 `<hash>`. It compares the compile with the earlier `$MAIN_DATA/semantic/databricks`, snapshot `sha256:<hash>`. `<count>` SQL step lines differ. The earlier compile is backed up at `<scratch path>/redeploy/before-<8 hex>`.
- **Grants rerun:** `pharma-infra databricks grants` ran after the deploy, with no `data` entry in the run tree. The sha256 of `grants.out` is `<hash>`.
- **Data link:** The run tree's `data` links to `MAIN_DATA`. The redeploy checked the plan, SQL and snapshot pins through the link. `benchmark-phase.sh` checks the link, the plan pin and the linked snapshot at each start.
- **SQL pin:** The SQL pin is `<hash>`, over `<count>` files in the deployed compile's `sql/`. The command `find data/semantic/databricks/sql -maxdepth 1 -type f -name '*.sql' -print0 | LC_ALL=C sort -z | xargs -0 cat | shasum -a 256` recomputes it in the run tree.
- **Deploy plan pin:** The sha256 of `data/semantic/databricks/deploy_plan.json` is `<hash>`, from the redeploy log. `benchmark-phase.sh` takes it as `DEPLOY_PLAN_SHA`.
- **Genie space:** The sha256 of the Genie space id is `<hash>`, from `space-id.sha256`. The id itself stays in `MAIN_ENV`. The live Genie part is `<hash>`, and it matched the committed part in the redeploy and at each `benchmark-phase.sh` start.
- **Arm N reference:** The arm N reference is `sha256:<hash>`. It is the hash that `pharma-neo reset --expect-db-id` printed before block 1, on Aura instance 1. The script resets once. Every later block's before hash must equal it.
- **Arm N backend:** Arm N uses Aura instance 1, over `neo4j+s`.
- **TLS:** `SSL_CERT_FILE` is the run venv's certifi `<version>` bundle at `<path from the log>`, as `certifi.where()` gave it. Its sha256 is `bb92c6ac31c92f4f553bffd6bf093db02c858c23e111b0b4df9bafa3fdbe00d1`. It is set process-wide for every step.
- **Watcher:** The watcher is at repo path `scripts/runs/benchmark-spend-stop.sh`, fixed by the run commit. Its exact command line is `<command line, no secret values>`.
- **Phase script:** `scripts/runs/benchmark-phase.sh` ran with `PHASE=B1` and `RUN_SHA` set to the run commit. The run commit fixes its contents. Its exact start command is `<command line, no secret values>`. It ran all 5 blocks in one run, with resumes `<none, or START_BLOCK values and fab2's go>`.
- **Schedule:** The batch is B1, arms W D N, 20 questions, seed 7, with `--holdout-questions eval/questions/holdout.yaml`. Block k runs replicate k, so 60 runs per block and 300 in all.
- **Cap:** The cap per block was `cap_usd=<value> source=<default or CAP_USD> start_block=<block>`, copied from `$SCRATCH/<PHASE>/cap.txt`. The default for B1 is $30 per block. If a resume added lines, this field gives every `cap.txt` line in order.
- **Reset command:** The exact command line is `<command line, no secret values>`.
- **Run command:** The exact command line for block k is `<command line, no secret values>`.
- **Grade commands:** The exact command lines are `<first call>` and `<rest>`. The script took each block's count from its jq count. It made no count call.
- **No change between blocks:** No layer, prompt, key, config or code change happens between blocks. If something seems to need one, the phase stops and the point goes to sem1.
- **Fabric left running:** `<yes or no>`, per the user.
- **Aura left running:** `<yes or no>`, per the user. Aura is never paused or deleted.

## Blocks

All times are UTC.

| Block | Commit | Start | End | Arm N before hash | Arm D hash | Arm N after hash |
|---|---|---|---|---|---|---|
| 1 | `<sha>` | `<start>` | `<end>` | `sha256:<hash>` | `sha256:<hash>` | `sha256:<hash>` |
| 2 | `<sha>` | `<start>` | `<end>` | `sha256:<hash>` | `sha256:<hash>` | `sha256:<hash>` |
| 3 | `<sha>` | `<start>` | `<end>` | `sha256:<hash>` | `sha256:<hash>` | `sha256:<hash>` |
| 4 | `<sha>` | `<start>` | `<end>` | `sha256:<hash>` | `sha256:<hash>` | `sha256:<hash>` |
| 5 | `<sha>` | `<start>` | `<end>` | `sha256:<hash>` | `sha256:<hash>` | `sha256:<hash>` |

- **Columns:** Block 1's before hash is the hash its reset printed. Blocks 2 to 5's before hash is the snapshot at the block start. Every before hash must equal the arm N reference. The arm N after hash is the snapshot after the block's runs. It must equal the before hash.
- **Record commit:** This record is committed in its own docs-only commit. The run commit is the main commit above, not the record's commit.
