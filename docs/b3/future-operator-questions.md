# Future operator questions

On 2026-12-06 the user asked for the rest of B3 to run autonomously, with no dialogs. This file collects each item that only the user can settle, for a later follow-up. The driver logs an item here and carries on with any work that doesn't depend on it.

## Commands for the user

**See where every item stands.** Run this at any time:

```
~/projects/neo4j-field/semantic-pharma-b3-scratch/operator-followups.sh status < /dev/null
```

**Item 1, done 2026-12-06.** Read and merge pull request #1:

```
gh pr diff 1 -R neo4j-field/semantic-pharma | less
```

```
gh pr merge 1 -R neo4j-field/semantic-pharma --merge
```

**Item 3, done 2026-12-06.** Apply the `approval.md` patch. Wait until the driver says no sealed run is going. The script refuses while one runs.

```
~/projects/neo4j-field/semantic-pharma-b3-scratch/operator-followups.sh approval < /dev/null
```

The script checks that the patch touches only its files, applies it to the `b3` worktree, runs the guard tests and commits the result. If a test fails, it prints the undo command and stops without committing. Tell the driver when it is done. The driver then checks the 13 pins and pushes `b3`.

**Item 14, done 2026-12-06.** Apply the patch that opens `reset_aura.py` to the driver, for arm N's rebuild. Wait until the driver says no sealed run is going.

```
~/projects/neo4j-field/semantic-pharma-b3-scratch/operator-followups.sh aura < /dev/null
```

The script checks the patch's pinned sha256, `e45a20e0…`, and that it touches only the guard, its tests and `approval.md`. It then applies the patch, runs the guard tests and commits. Applying it does not run the reset. The driver runs it after seq finds pre-registration 2.3 READY.

**Item 19, phase R4.** Apply the three R4 guard patches in this order, each when the driver says no sealed run is going. Applying a patch is not the go for its step. Each step still waits for your own go.

```
~/projects/neo4j-field/semantic-pharma-b3-scratch/operator-followups.sh r4-dbx < /dev/null
~/projects/neo4j-field/semantic-pharma-b3-scratch/operator-followups.sh r4-genie < /dev/null
~/projects/neo4j-field/semantic-pharma-b3-scratch/operator-followups.sh r4-aura < /dev/null
```

Each command checks its patch's pinned sha256, refuses until the step before it is committed, applies the patch, runs the guard tests and commits. The pins are `cdc43dc7…` for `r4-dbx`, `77eaa6ac…` for `r4-genie` and `5719cccb…` for `r4-aura`, rebuilt on 2026-12-07.

**Not ready yet:** `operator-followups.sh hooks`, item 4, refuses until rollout item 3's hook is on main. The scored batch go, item 5, and the `b3` merge, item 6, come at the end. The driver adds their commands here when they are ready.

## Rulings from the last dialog, 2026-12-06

- **Second miss:** If W's round 2 miss rate is under 0.40, the driver writes the pool anyway. The pool brief aims harder at each weak group, and the report discloses that calibration missed twice.
- **Live steps 4.6 to 4.8:** The driver may run them through `cal-step.sh` once their offline gates and seq's checks pass, with a $10 cap in all. It stops and logs on any failure.
- **Push and tag:** The driver may push `b3` and tag the CI-green commit `b3-batch` once seq gives READY and CI is green. It never force-pushes.
- **Scored batch:** The batch, step 5.1, waits for the user's go. The driver logs it here when it is ready.

## Open items

The script `~/projects/neo4j-field/semantic-pharma-b3-scratch/operator-followups.sh` handles items 1 to 4. Run it with `status` to see each item's state, then `pr`, `delete-branches`, `hooks` or `approval`. Each command checks its own preconditions first. `hooks` refuses until main has `.githooks/pre-push`, and `approval` refuses until the driver writes `b3-approval-4.4.patch` in the b3 scratch folder. Items 5 and 6 are decisions.

| # | Item | Blocks | Added |
|---|---|---|---|
| 1 | Done 2026-12-06: the user merged pull request #1. Was: Read and merge pull request #1, `rollout/ci-deptry` at `cdb7215b`, critical tier. The user pushed it and opened the PR on 2026-12-06. Its CI passed: offline checks, CodeQL and both analyses | Rollout items 1 to 5 | 2026-12-06 |
| 2 | Done 2026-12-06: the user deleted `op/b3-genie-error-sql` and `op/b3-relaxed-parse`, locally and on origin, with `operator-followups.sh delete-branches` | Nothing | 2026-12-06 |
| 3 | Done 2026-12-06: the user applied it as `9d49079e`, the driver checked the 13 pins and pushed `b3`. Was: Apply the `approval.md` patch, step 4.4. The driver wrote it on 2026-12-06 and fixed every finding of the independent reviewer. seq found two issues, M1 and S1. The driver fixed both and rebuilt the patch, sha256 `5c0336d6`. seq rechecked it and gave AGREE: it is ready for you. One docstring nit folds into the 5.1 patch, so the pin does not move now. With S1's fix, `pharma-bench run` over the batch plan stays refused, and the batch opens with its own small patch at your go. Apply it with `operator-followups.sh approval` when no sealed run is going. The patch opens the dry run and the batch manifest to the lead, with no `--resume`. It also closes a commit gap, item 10. Applying it does not start the batch | 4.4 | 2026-12-06 |
| 4 | The `core.hooksPath` change for the pre-push leak-scan hook, rollout item 3 | Rollout item 3 | 2026-12-06 |
| 5 | Go given 2026-12-06 by the user's message "scored batch approved". The cap figure is still open: step 5.1 needs one in the go. The plan file `eval/plans/b3.yaml` sets `cap_usd: 78`, and the 4.8 dry run, at $0.46 for 4 runs, projects about $42 for the batch. Keeping $78 needs no plan change. Any other figure changes the plan file first, and seq rechecks it. The guard patch `b3-approval-5.1.patch` must name the figure in `approval.md`, so it is rebuilt once the user names it. seq's order: seq gives READY on the 4.9 package, then the user names the cap and applies the patch, then CI is green, `b3` is pushed and tagged `b3-batch`, and the pre-registration hash is logged. The patched guard lets the batch run only when HEAD carries the `b3-batch` tag. The batch runs only after 4.8 to 4.12 pass, and through its own small guard patch, which the user applies. Any resume still needs its own go. Was: The scored batch go with its cap, step 5.1, and any resume | 5.1, 5.2 | 2026-12-06 |
| 6 | The merge of `b3` into `main`, step 7.1 | 7.1 | 2026-12-06 |
| 7 | Answered 2026-12-06 in a one-time dialog: the sealed runs of step B3-3 have a $60 cap in all. The driver stops and logs here if a run would pass it. Was: For information: sealed key checker runs cost more than the plan's $1 to $2 estimate. Round 2's run 4 keyed 15 questions for $4.22. Run 5 has a $7 cap. The pool's 90 questions would need about 6 checker runs at about $4 each and author runs on top, so about $40 to $50 in sealed runs for B3-3. Say if that needs a cap | Nothing | 2026-12-06 |
| 8 | For information: the identity that deployed the bench Genie space holds CAN MANAGE, so Genie counts it as an author. During B3, do not thumbs-up responses, download results or accept suggestions in that space. Task 4.6 found that only an author's actions can change the space. The drift table would show any change | Nothing | 2026-12-06 |
| 9 | For information: the guard reads command text, so a builder can run a script it wrote itself, such as `bash x.sh`. This hole predates B3 and is outside the 4.4 patch. A builder has no credentials, so it cannot start a paid step. Say if you want a rule for it | Nothing | 2026-12-06 |
| 10 | Answered 2026-12-06 in a one-time dialog: the plans stay as committed in `e411c4f3`. seq reviews them before the dry run. Was: The driver committed the two run plans, `eval/plans/b3.yaml` and `b3-dry.yaml`, on `b3` in `e411c4f3`. A lead commit may hold only `docs/` and `eval/questions/`, but the guard missed it: it read the staged list before the `git add` in the same command ran. The 4.4 patch closes the gap. The plans stay as committed unless you say to redo them through a builder branch. seq reviews them before the dry run either way | Nothing | 2026-12-06 |
| 11 | Answered 2026-12-06 in a one-time dialog: the open-gap bar stays. The report discloses it and the 13 replaced round 2 questions. Was: Should the open-gap bar be lifted? No layer describes the four warehouse tables `core.account`, `call_act`, `call_plan` and `territory`, so B3 bars questions that read them. 13 round 2 questions read them and are being replaced. Business rule BR-CUST-01 needs `core.account`, so lifting the bar would test knowledge that no arm has, which changes layer fairness. The driver keeps the bar unless you say otherwise | Nothing | 2026-12-06 |
| 12 | Answered 2026-12-06 in a one-time dialog: the driver pushes `b3` now and after later merges, never with force. Was: May the driver push `b3` before 4.11? B3's CI reads the builder brief from `origin/b3`, so each builder branch fails the Checks job at the scope fence until `b3` is pushed. The test shards still pass, and the local fast check runs the fence against local `b3`, so the driver records those as the evidence. A builder's push already carries the local `b3` commits to origin as ancestors of its branch. Pushing `b3` would only move the ref. The driver does not push `b3` until 4.11 unless you say so. seq requires a green CI run with the brief on `origin/b3` before `op/b3-similarity-check` merges, so that merge waits on this. The driver runs the script from the builder worktree meanwhile | Nothing | 2026-12-06 |
| 14 | Done 2026-12-06: the user applied the patch as `82153c0c`, and the rebuild's export hash matched B2's `7a1434a6`. Was: Answered 2026-12-06: the instance is gone, and the user chose (b), a rebuild, on a new Professional instance, aws us-west-2, 4GB, vector-optimized. The driver created it with `neo4j-cli` at the user's request. One step is left for you: apply the guard patch with `operator-followups.sh aura`, under Commands above. The driver writes 2.3 for seq, reads the new id, runs the reset and checks the export hash. Was: Arm N's Aura instance does not resolve. Task 4.7 found that the host in `NEO4J_URI` gives NXDOMAIN in DNS. It is the same URI as B2's `b2-live.env`, so it is B2's scored instance. Please look at it in the Aura console. (a) If it is paused, resume it. The driver then reruns the read-only export, and a hash equal to B2's `7a1434a6` closes 4.7. (b) If it is gone, N must be rebuilt on a new instance from the committed layer, which is unchanged since B2. That is a redeploy, which pre-registration 2.2 bars, so it needs your ruling, a 2.3 entry, seq's check and a guard patch that opens `reset_aura.py` to the lead. The export is sorted and deterministic, so a rebuilt graph whose export hash equals `7a1434a6` holds the same content as B2's. (c) Drop N from B3, which removes A2, A4 and A6 from the tested family. seq accepts (b) only with all six of these: a 2.3 entry that changes the N row to "rebuilt from B2's commit on a new instance"; the rebuild uses the same `reset_aura.py` path as C-3, on the unchanged layer; the equality test is export hash `7a1434a6` by the same export code, and a mismatch means (c), never a relabel; the Neo4j server version is recorded, and the report discloses it if it differs from B2's; no query runs on the new instance before the export check passes; and the report discloses the rebuild beside A2, A4 and A6. (c) is a 2.x change before the hash, and Holm goes from 6 rows to 3. The driver and seq recommend (a), then (b), then (c). The dry run, 4.8, runs N, so it waits on this. The Databricks half of 4.7 passed | 4.7, 4.8, the batch | 2026-12-06 |
| 15 | Answered 2026-12-06: the user meant the script-driven factory as a design question. The rebuild used `reset_aura.py`, and a background agent drafts the factory plan for B4. Was: Which script is "the new script with event driven calling of claude" that the user said arm N's rebuild will use? The driver found none in b3, main, scratch or git history. The identity read and the reset wait for the answer. seq's READY on 2.3 covers only the `reset_aura.py` path, so another script would need seq's check and a new patch | The rebuild, 4.7, 4.8 | 2026-12-06 |
| 16 | B3 redesign, 2026-12-06: the user moved Genie out of arm D into its own arm G, run on part of the pool, and asked for Databricks and Neo4j layer improvements. The plan is `docs/b3/b3-improved.md`. The 5.1 guard patch, the `b3-batch` tag and the $78 cap are on hold, and the batch does not run as pre-registered in 2.3. Answered 2026-12-06 in a dialog: G is a Claude agent with `genie_ask` only, on a seeded random 30, 10 per skill group; neither layer holds operational data; changes are design-driven with one smoke pass; R4 and R5 have a $15 cap. seq's R0 review is requested | Nothing | 2026-12-06 |
| 17 | Answered 2026-12-06 in a dialog: G gets `genie_ask` only, with no base tools. Was: For information, and a ruling if you disagree: arm G gets `genie_ask` and no base tools, so it has no `list_tables`, `describe_table` or `run_sql`. You said `genie_ask` is G's "only data tool". `list_tables` and `describe_table` read metadata only, so the other reading would keep them. The driver and seq read it as no base tools, so every G answer comes through Genie. Say if G should keep the two metadata tools. This does not block the build | Nothing now. G's arm wiring in lane E | 2026-12-06 |
| 13 | For information, and a possible cap raise: the B3-3 sealed runs may need about $70 to $80, over the $60 cap. Graph author run 1 spent $4.08 planning and wrote no question. At about $7 for 10 to 15 questions, the three groups may need $42 to $50 for authors, plus about $24 for the key checker. The driver keeps the $60 cap. It stops and logs here before any author run would eat into the checker's $24, so you can raise the cap or let the pool shrink. Update after Graph run 3: Graph is done at 30 of 30 for $16.36 in all, or about $12.30 without the wasted first run. That leaves $19.64 for authors, enough for raw-schema but likely not Databricks. One option for you, not a decision: run the key checker on Graph and raw-schema first, then give any spare to the Databricks author. A pool of fewer than 90 questions departs from the pre-registration, so only you can choose it. The driver keeps the stop rule | B3-3 near its end | 2026-12-06 |
| 18 | Answered 2026-12-06 in a dialog before the user left for the night. Overnight, agents finish R2 and run R3, then stop before live. The driver writes the three R4 guard patches for the user to apply in the morning, and makes no live calls and no spend. The source line budget is raised to fit the size after the last R2 branches, plus about 5%, through a builder branch with the reason logged. Factory Q7: starting `task.py` counts as the go for its own `task/<id>` branch push and pull request. The user merges every pull request, and items 4 and 5 keep their $25 cap in all | Nothing | 2026-12-06 |
| 19 | Phase R4, ready to apply once the two R4 scripts merge. The three guard patches, under Commands above, open the Databricks redeploy (`deploy_layers.py --databricks-only`), arm G's fresh Genie space (`fresh_genie.py`) and arm N's rebuild (`reset_aura.py`), each to the driver only and only on committed inputs. The driver's rulings: the redeploy runs the grants for D's new objects and skips the key check, because each R4 script refuses data that does not match the manifest hash committed in `contracts/tables.json`. That hash is the one B2 recorded. seq's review of 2026-12-07 found the first patches checked a git-ignored `data/` folder, so the patches were rebuilt to require `contracts` as committed. No Aura reset runs before the `r4-aura` patch is applied and you give the go. The two scripts are being built offline. Each live step needs your go, under the $15 cap shared by R4 and R5 | R4 | 2026-12-07 |
