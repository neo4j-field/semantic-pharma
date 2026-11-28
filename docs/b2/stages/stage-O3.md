# Stage O3

**Written:** 2026-11-28T10:14Z by the lead. **Started:** 2026-11-28T05:23:59Z at b2 361ab55. **Ends:** a checkpoint at about 5 hours. Work goes on into stage O4 with no stop.

## Merged

Into `b2` from work branches, each with a reviewer's APPROVED and a green CI run on the merged tip. The board's "Merged in O3" line gives every reviewed tip, merged tip and CI run.

| Branch | Track | What |
|---|---|---|
| `q-business-spec-2` | Q | B-3, the business spec. |
| `q-check-facts-2` | Q | Validator part 2. |
| `r-input-manifest-2` | R | B-9 part 2, the input manifest and the run checks that read it. |
| `q-check-mix` | Q | Validator part 3. |
| `s-extract` | S | B-7 part 2, the extractor. |
| `c-federation-check` | live | The C-2 script body. |
| `l-metadata-graph` | L | B-5 part 3, the metadata-only graph. |
| `r-bench-run` | R | B-9 part 3, `pharma-bench run` and `manifest`. |
| `s-scores` | S | B-7 part 3, the scores. |
| `q-check-rerun` | Q | Validator part 4, the rerun mode. |
| `q-check-floor` | Q | R1, validator part 5. |
| `s-leak-scan` | S | R12, the G5 leak scan. |
| `l-certified-nodes` | L | B-5 part 4, the last B-5 part. |
| `r-sealed-inputs` | R | R10 and R11. |
| `r-report-core` | R | B-9 part 4, report tables 1 to 3. |
| `r-infra-start` | R | The infra stop at phase start. |
| `s-b1-schemas` | S | B-6, the typed B1 answer schemas. |
| `s-report-columns` | S | The R5 and R6 scores columns. It merged as is after two fix rounds. Its open finding was fixed in `r-report-effort`. |
| `r-report-effort` | R | B-9 report part 2: the effort ranges, SQL quality and safety tables (R4 to R7). |

The operator merged the kit fix `op/b2-scope` at b2 f1a5c35.

**Lead docs on `b2`:**
- R16 moved the plan's proposal recap and Phases 0 and 1 to `docs/b2/plan-history.md`, with the R18 rewrites.
- The R9, R10, R12, R13 and R17 plan edits are in.

**Live steps:**
- **C-2 federation check:** It ran twice. The first run was refused (BLK-7). The rerun at 08:16Z passed, and its results are in `docs/b2/federation-c2.md`.
- **B-4 authoring:**
  - The Claude half (CQ) is authored: 24 questions with final keys. The validator passes.
  - Codex authoring run 1 (GQ) exited 0 with the validator passing. Its read check was FLAGGED (BLK-10).

## In flight

| Branch | State |
|---|---|
| `wp/d-scope-docs` | The scope file's design and proposal edits. Pushed at e410c61, fast check CLEAN, 255 changed lines. The builder is waiting on its CI run. |
| `wp/l-knowledge-parity` | B-8 part 1. Parked unpushed at b0fd3a9 on BLK-11, with its worktree kept. |

## Spend against caps

| Cap | Spent |
|---|---|
| Live phases | $0 of $236. No benchmark phase has run. C-2 ran only its warehouse checks. |
| Codex | Author 1 of 1 (attempt 1 of 2), revise 0 of 4, key 0 of 2, rekey 0 of 3. The first author call exited 5 on auth before the run and used no attempt. |

## Open blocked entries

- **BLK-9:** No allow rule runs the leak scan. The operator is taking it into the next kit fix, before the tag.
- **BLK-10:** The Codex read check FLAGGED 2 files after authoring run 1. The GPT half, the generator change and keying wait on it.
- **BLK-11:** The B-8 knowledge parity test does not fit the semantic test budget.
- **BLK-12:** No allow rule runs the scoring commands for the C-1 B1 re-score.

## Counts for the stage

These counts come from the builder reports the audit log records. Not every report early in the stage gave all four counts, so the first three are lower bounds.

| Count | Value |
|---|---|
| Fast check exit 3s | 0 reported. |
| Denied calls | At least 9. Builders had 6: one `git grep` with an escaped space, two `git fetch origin b2` calls sent by a wrong lead message, one `git grep -n -o`, one `git grep "eval"` and one shell loop from the Claude author. The lead had 3: `shasum`, `git fetch origin` and one `git grep` whose pattern held a dollar sign. None was retried another way. |
| Fix rounds | 4: `s-scores` 1, `s-b1-schemas` 1 and `s-report-columns` 2. |
| Builder `git merge b2` commits | At least 22, all asked for. `l-certified-nodes` alone took 4. |

## Notes for the operator

- **Merge waves:** Each code merge sent every open branch back for one asked-for `git merge b2`, a return check and a CI run. Fewer branches at once in the eval package would cut that work.
- **Line budgets:** The eval and semantic packages are still far over budget. B-8 is stopped on the semantic test budget (BLK-11). Every eval branch had to delete as many lines as it added.
- **The lead's own greps:** A `git grep` pattern that holds `$` is denied. The lead keeps such patterns out.

## Stage mypy fix

- **What failed:** The Stage mypy job on 594043e, CI run 46134282969, failed with 17 errors in 8 files.
- **The split:** One branch could not take the whole fix under the test ratio rule, so the fix was split in two.
- **Source half:** `x-stage-mypy-o3` merged at b2 a70dd89, from reviewed tip 6acbeb5, CI run 46135558453.
- **Test half:** `x-stage-mypy-o3-tests` merged at b2 6498926, from reviewed tip 719bacf, with merged tip af8ef3e, CI run 46136208316.
- **Result:** With both halves in, full mypy prints `Success: no issues found in 356 source files`.

## Next stage plan (O4)

1. **d-scope-docs:** Return check, review and merge.
2. **Report part 3:** Write the brief once `d-scope-docs` merges. It covers the other section 11.4 tables, the G6 and go rule checks and the `not_expressible.yaml` read.
3. **Operator rulings:**
   - BLK-10 unblocks the generator change, the trap rerun and both keying runs.
   - BLK-11 unblocks B-8.
   - BLK-12 unblocks C-1.
4. **Track X row (1):** Brief it when its paths are free of `l-knowledge-parity`.
5. **C-4 dev pilot:** Write the brief from R2 and R17 when C-3 is runnable.
6. **Lead docs fix:** The stale `pipeline.md` and `eval-and-teardown.md` lines from the Later list.
