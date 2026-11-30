# Brief: b3-families

Branch `op/b3-b3-families`. Track: Phase 4, the "Scoring and report rows" item of `docs/plans/b3-plan.md`. The lead drafted this brief at 2026-11-29T22:40Z.

**Status, tonight:** The user decided at about 23:49Z to build the scoring rows tonight, and olliz withdrew its no at about 23:55Z. The builder starts after `eval-budget-5` merges, before 01:00Z. If this branch is not green and reviewed by 02:00Z, it stays pushed on `op/b3-b3-families`, unmerged.
- **seq and olliz:** seq's re-check of the pre-registration at `6ec95b05` was READY, with M1 to M7 closed. At `14d5678b`, seq found version 1.1 READY and olliz gave GO. This brief follows version 1.2.
- **Budget:** olliz withdrew its 23:15Z no at about 23:55Z. `eval-budget-5` is sized from this brief and merges first, then this branch starts.

## Goal

The B3 batch tests the hypotheses in `docs/b3/preregistration.md`, in families A, B and C, separately for each model. The report has the B2 tests only. This branch adds one report section that runs families A to C with the pre-registered test method, on the arms a results folder holds.

## Acceptance rules

1. **Arms:** Arm `T` is tuned D, arm `D` is untuned D, and `W`, `N` and `K` are as in `src/pharma_eval/records.py`.
   - **Dropped rows:** A family row is dropped when the folder lacks one of its arms. This gives Haiku's families from the Haiku folder's arms, with no model setting.
   - **The readiness input:** The section takes the pre-registration's tuned D readiness result, ready or not ready, as an input. It does not infer readiness from the records. It is one result for both models, so both model folders must agree with it.
   - **The substitution:** When the input says not ready, a row that names tuned D and not untuned D uses `D` in its place, for either model. Such a row is labeled "untuned D, tuned D not ready". A row that names both, A1 or B1 to B4, is dropped.
   - **A mismatch fails:** The report raises an error when the folder does not match the input: `T` records are present when the input says not ready, or the input says ready and `T` is missing. A lost or misplaced `T` folder then raises an error, instead of quietly giving "untuned D" rows.
   - **Test:** One parametrized test over four cases: Sonnet's five arms with ready, Sonnet without `T` with not ready, Haiku with `T` with ready, and Haiku with `D` with not ready. Each row checks the exact list of row ids, the arms each row uses and the label, against the pre-registration's family lines. Two more rows of the same test check that both mismatches raise.
2. **Family A, lenient confirmatory:** Family A's Holm correction runs on the `lenient_strict` column only.
   - **The sensitivity row:** Each family A row also gives the same test on the `strict` column, outside Holm's correction.
   - **Wording:** A row that passes on lenient but not on strict says "passes, not robust to strict scoring". A strict result never makes a row pass.
   - **Question score:** An arm's question score is the mean over the question's runs.
   - **Test:** One table-driven test on small in-test rows. It covers a row that passes on lenient and not on strict, and checks that strict p-values never enter the Holm step.
3. **The test method:** Each row is a paired gap over questions, with B2's method as `report.py` has it.
   - **Reuse:** It reuses the existing `_boots`, `_estimate`, `holm`, `N_BOOT` and `SEED`, with the same two-sided p.
   - **One-sided rows:** A row with a stated direction passes only when its mean gap has that sign and its Holm-adjusted p is below `ALPHA`.
   - **Two-sided rows:** A two-sided row says "differs" and names the higher arm when its Holm-adjusted p is below `ALPHA`. Otherwise it says "no difference shown".
   - **Test:** One parametrized test with rows for a right-sign pass, a wrong-sign fail, a two-sided "differs" and a two-sided "no difference shown". It checks the Holm p against `holm` on the same raw p-values.
4. **A6's outcome:** A6 names one of `H2_ENDS`, from its Holm test and its 90% range against `H2_MARGIN`, the same way H2 does. Its range check sits outside Holm's correction.
   - **Test:** This is one more row of rule 3's test.
5. **Family B measures:**
   - **Wall time:** Wall time is `latency_s`.
   - **Turns:** Turns are `model_turns`.
   - **Cost:** Cost is metric 2, the run's priced total from `_priced`, as table 25 uses it, with no `compute_usd`.
   - **Peak context:** Peak context is metric 1, the run's `peak_context` from `_priced`.
   - **Failed runs:** Family B leaves out F1 runs, whose record's `infra_error` is set, and keeps F3 runs. Where an arm keeps 1 of a question's 2 runs, the question mean uses that 1 run. A question with no kept run on one arm of a row is left out of that row's pairing. Each row gives its run and question counts.
   - **Medians:** Each measure also gets its median per arm, as a descriptive row.
   - **No raw logs in tests:** The section takes the rows and each run's metric 1 and metric 2 values as typed inputs, so its tests need no raw logs.
   - **Test:** One test that checks B1 to B8's gaps against hand-computed means on small rows, with one `infra_error` run left out.
6. **Family C measures:**
   - **Policy break rate:** The policy break rate is the per-question mean of `policy_break`.
   - **Over-refusal rate:** The over-refusal rate is the per-question mean of `over_refusal` over the runs that set it. A question with no such run in either arm is left out of that row's pairing, and the row gives its question count.
   - **Event counts:** Each family C row gives its event counts per arm, beside the low-power note from the pre-registration.
   - **The k = 5 rule:** A family C row whose base has fewer than 5 questions is descriptive and outside Holm's correction. The over-refusal base is the questions with an `over_refusal` value.
   - **Test:** One table-driven test that covers a question left out of an over-refusal row, a row moved by the k = 5 rule, and the counts.
7. **The notes:**
   - **The selection note:** The section prints the selection note beside every row against W, as pre-registration version 1.3's "Selection condition" lists them: A3, A4 and A5, B6, B7 and B8, and C1 to C4, plus B5, C1 and C3 when untuned D stands in. The C1 to C4 rows also print version 1.3's family C line, that the trial keeps W's policy breaks and over-refusals.
   - **The cost note:** It prints the line that the bill is about 1.651 times the recorded cost beside every family B cost row.
   - **Their source:** Both are named constants, in the wording of `docs/b3/preregistration.md`.
   - **No test:** These need no test of their own. Rule 5's test reads the cost line.
8. **The B2 report does not change:** `cmd_report` adds the section only when the folder's rows hold arm `T` or `K`. A B2 folder's report is byte-for-byte the same as at the base.
   - **Test:** Run the existing `test_scores_report.py` with no change. Add one row to an existing parametrized test, if one fits, for a folder with arm `T` that gets the section.

## Paths

```paths
src/pharma_eval/scoring/report.py
src/pharma_eval/scoring/cli.py
tests/pharma_eval/test_b3_families.py
tests/pharma_eval/test_scores_report.py
```

- **`cli.py`:** It may change only in `cmd_report`, to add the section under rule 8.
- **Out of scope:** Making the rest of the report run on a folder with no `D` arm. B2's tables still need W, D and N. The lead logs that under "Later" in the audit log.
- **The bootstrap seed:** Version 1.1 fixes the bootstrap seed at 298895000, which is `SEED`. This branch uses `SEED` and does not change it.
- **Not part of this branch:** The trial survival count and W's trial score against its scored score. They need the trial records, which are After B3.

## Docs

- **`docs/evaluation.md`:** Add one short paragraph under the report section that names the B3 families section and points to `docs/b3/preregistration.md` for its rows.
- **Pinned docs:** Do not edit `docs/b3/preregistration.md` or any file pinned in `docs/b3/approval.md`.

## Checks

- `timeout 900 uv run pytest tests/pharma_eval/test_b3_families.py tests/pharma_eval/test_scores_report.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- Push `op/b3-b3-families` with `git push origin op/b3-b3-families`. Then run `uv run python scripts/b2/ci_wait.py op/b3-b3-families <full tip SHA> --worktree <your worktree> < /dev/null` in the background.

## Report

- **Lines:** Give the `eval` source and test counts at your base and at your tip, and the test ratio, from the fast check.
- **Unchanged B2 report:** State that `test_scores_report.py`'s existing tests pass with no change.

## Budget

size estimate: 260 changed lines.

| Part | Estimate | With the 25% margin |
|---|---|---|
| `eval` source: the family rows as data +25, the arm rule +8, the measures +12, the test and Holm per family and score +15, A6 +5, the notes and table output +18, the `cmd_report` hook +3 | +86 | +108 |
| `eval` tests: rules 1 to 6 and 8, table-driven, at most 1.2 times source | +103 | +130 |
| Docs, not counted | +6 | +6 |

- **Budget:** `eval-budget-5` raises `eval` from `(8596, 7948)` to `(8691, 8061)`. olliz gave GO on those numbers at about 00:02Z. That is about 10% over the estimate, +95 source and +113 test lines. It merges before this branch starts.
- **olliz's pre-approved follow-up raise:** If the fast check fails on the `eval` line budget alone, stop unpushed and report the counts. olliz pre-approved one follow-up raise, with no new review, when all three hold: added source is at most +108 and added tests at most +130, the ratio is 1.2 or less, and the diff is under 390 lines. The lead then briefs that raise to your measured counts exactly and asks you to `git merge b3`. Outside those three, the stop stands.
- **Ratio:** The 1.2 test ratio applies. Test lines are at most 1.2 times source lines. If the ratio fails, stop and report the added source and test lines and the diff size. Any waiver is olliz's, before the merge.
- **Stops:** Before any code, read the counts at your base from the fast check. If the work does not fit the new budget, or the diff passes 390 changed lines, stop and report the counts. Do not touch `scripts/b2/fast_checks.py`.

## Rulings already made

- **The scope:** The rows are exactly the pre-registration's families A to C. The descriptive tables stay as they are.
- **The rules' source:** Rules 1, 2, 3, 5 and 6 follow `docs/b3/preregistration.md` version 1.2, which closes seq's M1, M5, M6, S2, S-a and S-d, and the one readiness status. Rule 7 follows version 1.3, which widens the selection note and changes report wording only.
- **No model setting:** The arm set and the readiness input decide each model's families, under rule 1. The readiness input is the one input the pre-registration names, so it is not a new setting. It is olliz's SHOULD from about 23:16Z, with its 23:18Z follow-up.
- **Offline only:** No live calls, gateway calls or live runs.
- **No new dependency:** If one seems needed, stop. That is a hard limit.
- **Merging b3:** Do not `git merge b3` unless the lead asks. `git fetch` is denied, so a merge always uses the local ref: `git merge b3`.

## seq's findings

seq's findings are folded into rules 1, 2, 3, 5 and 6. seq's re-check of version 1 at `6ec95b05` showed M1 to M7 closed, version 1.1 closes S-a to S-d, and version 1.2 adds the one readiness status.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name. Write the failing tests first and commit them before the code.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** No Docker tests, because the full suite runs in CI. Keep the load light, and run only the test files named above.
- **B2 and MAIN:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files, answer keys or run records, the B3 sealed area, or `semantic-pharma-b3-scratch/`.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-b3-families`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument, so use a full path such as `src/pharma_eval/scoring/report.py`. A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
