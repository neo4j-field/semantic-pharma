# Future operator questions

On 2026-12-06 the user asked for the rest of B3 to run autonomously, with no dialogs. This file collects each item that only the user can settle, for a later follow-up. The driver logs an item here and carries on with any work that doesn't depend on it.

## Rulings from the last dialog, 2026-12-06

- **Second miss:** If W's round 2 miss rate is under 0.40, the driver writes the pool anyway. The pool brief aims harder at each weak group, and the report discloses that calibration missed twice.
- **Live steps 4.6 to 4.8:** The driver may run them through `cal-step.sh` once their offline gates and seq's checks pass, with a $10 cap in all. It stops and logs on any failure.
- **Push and tag:** The driver may push `b3` and tag the CI-green commit `b3-batch` once seq gives READY and CI is green. It never force-pushes.
- **Scored batch:** The batch, step 5.1, waits for the user's go. The driver logs it here when it is ready.

## Open items

The script `~/projects/neo4j-field/semantic-pharma-b3-scratch/operator-followups.sh` handles items 1 to 4. Run it with `status` to see each item's state, then `pr`, `delete-branches`, `hooks` or `approval`. Each command checks its own preconditions first. `hooks` refuses until main has `.githooks/pre-push`, and `approval` refuses until the driver writes `b3-approval-4.4.patch` in the b3 scratch folder. Items 5 and 6 are decisions.

| # | Item | Blocks | Added |
|---|---|---|---|
| 1 | Read and merge pull request #1, `rollout/ci-deptry` at `cdb7215b`, critical tier. The user pushed it and opened the PR on 2026-12-06. Its CI passed: offline checks, CodeQL and both analyses | Rollout items 1 to 5 | 2026-12-06 |
| 2 | Done 2026-12-06: the user deleted `op/b3-genie-error-sql` and `op/b3-relaxed-parse`, locally and on origin, with `operator-followups.sh delete-branches` | Nothing | 2026-12-06 |
| 3 | Apply the `approval.md` patch, step 4.4. The driver wrote it on 2026-12-06 and fixed every finding of the independent reviewer. seq found two issues, M1 and S1. The driver fixed both and rebuilt the patch, sha256 `5c0336d6`. seq rechecked it and gave AGREE: it is ready for you. One docstring nit folds into the 5.1 patch, so the pin does not move now. With S1's fix, `pharma-bench run` over the batch plan stays refused, and the batch opens with its own small patch at your go. Apply it with `operator-followups.sh approval` when no sealed run is going. The patch opens the dry run and the batch manifest to the lead, with no `--resume`. It also closes a commit gap, item 10. Applying it does not start the batch | 4.4 | 2026-12-06 |
| 4 | The `core.hooksPath` change for the pre-push leak-scan hook, rollout item 3 | Rollout item 3 | 2026-12-06 |
| 5 | The scored batch go with its cap, step 5.1, and any resume | 5.1, 5.2 | 2026-12-06 |
| 6 | The merge of `b3` into `main`, step 7.1 | 7.1 | 2026-12-06 |
| 7 | For information: sealed key checker runs cost more than the plan's $1 to $2 estimate. Round 2's run 4 keyed 15 questions for $4.22. Run 5 has a $7 cap. The pool's 90 questions would need about 6 checker runs at about $4 each and author runs on top, so about $40 to $50 in sealed runs for B3-3. Say if that needs a cap | Nothing now | 2026-12-06 |
| 8 | For information: the identity that deployed the bench Genie space holds CAN MANAGE, so Genie counts it as an author. During B3, do not thumbs-up responses, download results or accept suggestions in that space. Task 4.6 found that only an author's actions can change the space. The drift table would show any change | Nothing | 2026-12-06 |
| 9 | For information: the guard reads command text, so a builder can run a script it wrote itself, such as `bash x.sh`. This hole predates B3 and is outside the 4.4 patch. A builder has no credentials, so it cannot start a paid step. Say if you want a rule for it | Nothing | 2026-12-06 |
| 10 | The driver committed the two run plans, `eval/plans/b3.yaml` and `b3-dry.yaml`, on `b3` in `e411c4f3`. A lead commit may hold only `docs/` and `eval/questions/`, but the guard missed it: it read the staged list before the `git add` in the same command ran. The 4.4 patch closes the gap. The plans stay as committed unless you say to redo them through a builder branch. seq reviews them before the dry run either way | Nothing now | 2026-12-06 |
| 11 | Should the open-gap bar be lifted? No layer describes the four warehouse tables `core.account`, `call_act`, `call_plan` and `territory`, so B3 bars questions that read them. 13 round 2 questions read them and are being replaced. Business rule BR-CUST-01 needs `core.account`, so lifting the bar would test knowledge that no arm has, which changes layer fairness. The driver keeps the bar unless you say otherwise | Nothing now | 2026-12-06 |
| 12 | May the driver push `b3` before 4.11? B3's CI reads the builder brief from `origin/b3`, so each builder branch fails the Checks job at the scope fence until `b3` is pushed. The test shards still pass, and the local fast check runs the fence against local `b3`, so the driver records those as the evidence. A builder's push already carries the local `b3` commits to origin as ancestors of its branch. Pushing `b3` would only move the ref. The driver does not push `b3` until 4.11 unless you say so. seq requires a green CI run with the brief on `origin/b3` before `op/b3-similarity-check` merges, so that merge waits on this. The driver runs the script from the builder worktree meanwhile | The 3.2 merge | 2026-12-06 |
