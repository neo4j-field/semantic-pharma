# B3 benchmark backlog

Written 2026-11-29T09:37Z by the B3 lead for Phase 3 of `docs/plans/b3-plan.md`. Sources: the plan's seed list, `docs/plans/b2-pretag-gaps.md`, `docs/plans/b2-pretag-findings.md` (both on `main`), and the "Later" section of `docs/b2/audit-log.md` at `b2-start`, the copy in this tree. The B2 tree itself is out of reach of the lead's tools, so later B2 notes are not in this list.

Each item gets one branch of at most about 400 changed lines, a failing test first and one review. **Tag D** marks "B3 code, B2 report only discloses": B3 fixes the code, and the B2 report only states the gap. Sizes are changed lines, source plus tests.

BLK-2 cleared at the start of stage O2, so no item waits on it. "Open" means the item has no branch yet.

## Seed list

| # | Item | Owner paths | Size | Test | Tag | Waits on |
|---|---|---|---|---|---|---|
| 1 | Go rules: a row for a section with no records, and G1 counts only infra attempts after the last `--resume` | `src/pharma_eval/scoring/report.py` (`go_rules`) | 80 | one table test: empty section shows a FAIL row; a resumed section that passes after the resume passes G1 | D | Done 2026-11-29T12:24Z in `go-rules` (`220d173e`) |
| 2 | Holdout audit gives a useful result when every run is a holdout run | `src/pharma_eval/scoring/holdout_audit.py` | 60 | all-holdout fixture gives a named result, not an empty table | D | Done 2026-11-29T12:36Z in `holdout-audit` (`f0f7be02`) |
| 3 | Records carry the real layer snapshot, not a fixed `none` | `src/pharma_eval/agent/runner.py`, `src/pharma_eval/agent/manifest.py` | 80 | a run record's `layer_snapshot` equals the manifest's snapshot id | D | Done 2026-11-29T13:06Z in `layer-snapshot` (`45cf3e38`); read from the compiled layer's `snapshot.json`, not the manifest |
| 4 | Query-history route fill: scoring reads Genie statements from a recorded query-history file and fills arm D route, decoy, first-SQL and SQL-quality rows for runs with no Genie SQL | `src/pharma_eval/scoring/route.py`, `src/pharma_eval/scoring/cli.py`, `tests/fixtures/` | 300 | recorded fixture: a run with `genie_missing` gets route rows from the file; a run that has SQL keeps its own | D | Done 2026-11-29T13:55Z in `history-route` (`51c0652c`) |
| 5 | Report wording: "percent" spelled out; Table 4 "partial: 0" and SQL-quality "no Genie SQL" say what they mean | `src/pharma_eval/scoring/report.py` | 40 | table test over the three rendered strings | D | Done 2026-11-29T14:28Z in `report-wording` (`98647b79`) |
| 6 | Validator: a unit with no tolerance fails | `scripts/b2/check_questions.py` | 30 | one row added to the validator's table test | | Done 2026-11-29T14:36Z in `validator` (`1798dbb8`) |
| 7 | Manifest validation gets a test | `tests/pharma_eval/` only | 40 | bad manifest values raise, one table test | | Done 2026-11-29T14:37Z, no branch: already covered by `test_manifest_file_is_validated` |
| 8 | Leak scan skips a question file with `dropped: true` | `scripts/b2/leak_scan.py` | 20 | a dropped file with a leak passes; a live one fails | | Done 2026-11-29T14:48Z in `leak-scan-dropped` (`68ad35c6`) |
| 9 | Key check gets its own entry point, so a question-only round needs no redeploy | `scripts/live/deploy_layers.py` | 60 | the key-check entry runs on a recorded fixture with no deploy call | | Done 2026-11-29T14:55Z in `key-check-entry` (`bac02ef2`) |
| 10 | `arms.yaml` dry run reads `--config-dir`, not a fixed repo path | `src/pharma_eval/agent/prompts.py`, `src/pharma_eval/agent/cli.py` | 50 | dry run with a tmp config dir lists that dir's tools | | Done 2026-11-29T15:21Z in `arms-config-dir` (`912b98cc`); also touched `runner.py` |
| 11 | Genie error envelope keeps `meta.sql` when the result fetch fails | `src/pharma_eval/agent/genie.py` | 40 | recorded failing fetch still records the SQL | D | Closed 2026-11-29T15:30Z, no branch: the fast check's test ratio blocks the fix, and item 4's history fill covers these runs |
| 12 | `.gitignore` covers `eval/results/p0/` and `eval/results/b2/` | `.gitignore` | 5 | covered by the batch-config results test | | Folds into `batch-config` if that brief's `/eval/results/` line lands |
| 13 | Setup writes `40_governance.sql`, and a check confirms its snapshot | `src/pharma_semantic/databricks/compile.py`, `src/pharma_eval/agent/governance_check.py` | 120 | compile output holds the file; the check fails on a changed snapshot | | Deferred to B4 2026-11-29 ~16:30Z (user, toq's dialog "Defer 6 low-value fixes"): it does not change how B3's next batch is scored |
| 14 | `launch.py next` keeps the stage-stop marker until the resume succeeds | `scripts/b2/launch.py` (pinned) | 30 | a failed resume leaves the marker | | Done 2026-11-29T10:49Z in `launch-config` (`be983f69`); re-pin is BLK-4 |

## Pretag findings and gaps

| # | Item | Owner paths | Size | Test | Tag | Waits on |
|---|---|---|---|---|---|---|
| 15 | S-8: the arm D guard checks masks as well as row filters | `src/pharma_eval/agent/sql_guard.py`, `src/pharma_eval/agent/governance_check.py` | 100 | a query that reads a masked column is flagged | D | Deferred to B4 2026-11-29 ~16:30Z (user, toq's dialog "Defer 6 low-value fixes"): it does not change how B3's next batch is scored |
| 16 | S-10: extract spend is charged to the cap in code, not added by hand | `src/pharma_eval/scoring/extract.py`, `src/pharma_eval/agent/cost.py` | 80 | an extract call's cost counts toward the cap; over the cap refuses | D | Done 2026-11-29T16:32Z: `extract-cap` (tip 878b66eb) merged in the pair `72317cde`, `b3` CI 46284422929 green |
| 17 | S-11: the model temperature is set and recorded | `src/pharma_eval/agent/llm.py`, `src/pharma_eval/agent/config.py` | 40 | the request carries the configured temperature; the record holds it | D | Closed 2026-11-29T15:41Z, no branch: `claude-opus-5-5` refuses `temperature` with a 400; the B2 report gives one disclosure line |
| 18 | S-1 point 4: `route.py` reads a committed metric view to source table map, so a metric view read counts as its source tables | `src/pharma_eval/scoring/route.py`, a data file under `eval/config/` | 120 | a metric view read scores as its sources; a test checks the map against the metric view YAML | D | Done 2026-11-29T16:32Z: `route-metric-views` (tip 031b96fe) merged in the pair `72317cde`, `b3` CI 46284422929 green |
| 19 | Open gaps 1 to 6 (roles, teams, "our packs" scope, platforms, `warehouse_metadata` for 4 tables, standards), in both layers | `semantic/` knowledge YAML for both arms | 300, maybe two branches | the item parity test covers each new item in both arms | | Open; layer content, so it lands before any Phase 4 deploy, never on a live B2 layer |

## B2 reviewer notes

These are the open notes from the B2 "Later" section that touch benchmark code. Notes on docs, stale comments or line-paying rewrites go in one lead docs pass or wait for a branch that owns the file.

| # | Item | Owner paths | Size | Test | Tag | Waits on |
|---|---|---|---|---|---|---|
| 20 | Parse: "percent" as a unit word; a list for a numeric fact is not logged as unparsed; "mg/m²" fold; a scale word such as "12 thousand" is not read as 12 | `src/pharma_eval/scoring/extract.py`, `src/pharma_eval/scoring/compare.py` | 120 | one table test of the answer strings | D | Held 2026-11-29T15:55Z (toq) until item 26's lenient-scorer port merges; then cut to what the lenient rules do not cover. 2026-11-29T16:28Z: folds with item 21 into one branch, `parse-compare`, because both own `compare.py`; about 160 lines after the cut. Its paths are free now. Done 2026-11-29T16:47Z in `parse-compare` (`3579801b`, tip 58a5be5e), cut to scale words and list-not-unparsed; "percent" and "mg/m²" were dropped |
| 21 | Compare: exact scalar `4217.0` against `4217`; date key with a time; `SELECT ... INTO` rejected by `fact_tree`; empty two-column set shape | `src/pharma_eval/scoring/compare.py`, `scripts/live/deploy_layers.py` | 100 | one table test | D | Held 2026-11-29T15:55Z (toq) until item 26's lenient-scorer port merges; then cut to what the lenient rules do not cover. 2026-11-29T16:28Z: in `parse-compare` with item 20. Done 2026-11-29T16:47Z in `parse-compare` (`3579801b`, tip 58a5be5e): number against text, date against midnight, and SELECT INTO; the empty two-column shape was dropped |
| 22 | Report columns: `gov04_kinds` counts each kind in one call and reads the `AuditPolicy` in use; `sql_origins` keeps metadata lookups and `uc_get_reference`/`uc_check_policy` out of data statements | `src/pharma_eval/scoring/report.py`, `src/pharma_eval/scoring/auditor.py` | 120 | one table test over recorded statements | D | Deferred to B4 2026-11-29 ~16:30Z (user, toq's dialog "Defer 6 low-value fixes"): it does not change how B3's next batch is scored |
| 23 | Runner: a restarted phase that already hit the infra limit checks it at start; `pharma-eval run` bad args give a config error, not a `ValidationError` after connect | `src/pharma_eval/agent/runner.py`, `src/pharma_eval/agent/cli.py` | 80 | one table test | | Deferred to B4 2026-11-29 ~16:30Z (user, toq's dialog "Defer 6 low-value fixes"): it does not change how B3's next batch is scored |
| 24 | Runbook scoring steps pass the holdout questions and key, so a rescore keeps the holdout runs | `docs/runbooks/eval-and-teardown.md` | 10 | none, docs | | lead docs pass |
| 25 | A B1 rescore on `b2` refuses because `--schemas eval/b1_schemas` hashes all of `eval/`; pick a holdout folder | `src/pharma_eval/scoring/cli.py` | 60 | rescore with the schemas folder passes the hash | D | Deferred to B4 2026-11-29 ~16:30Z (user, toq's dialog "Defer 6 low-value fixes"): it does not change how B3's next batch is scored |
| 26 | The relaxed parse rule, design O-16, as one offline rescore after B2.b | `src/pharma_eval/scoring/` | 150 | recorded fixture lists the values only the relaxed rule reads | D | Re-scoped 2026-11-29T15:55Z (toq): port daz's lenient scorer from MAIN onto `b3`, which replaces O-16. `relaxed-parse` was stopped unmerged. Done 2026-11-29T16:16Z in `lenient` (`30e3684c`, tip 7f53726e): a byte copy of MAIN `bd2eba7a` minus the real-data alias test, with the `eval` budget waived for the port. 26b `lenient-wire` (16:09Z) adds the lenient fact score next to the strict one in `scores.py`, briefed after `extract-cap` merges. 26b done 2026-11-29T16:47Z in `lenient-wire` (`3579801b`, tip 69d60f56) |
| 27 | Stale config and dependency lines: `FabricAuth`, `mssql_python`, ruff per-file ignores for deleted files, `DEPLOYED_GOVERNANCE_SQL` | `pyproject.toml`, `src/pharma_eval/agent/config.py` | 60 | existing tests; a new dependency is never added | | Deferred to B4 2026-11-29 ~16:30Z (user, toq's dialog "Defer 6 low-value fixes"): it does not change how B3's next batch is scored |

## Context and cost, offline (plan rev 6)

Added 2026-11-29T16:21Z from the plan's "Context and cost, offline" section, which the user asked for. toq relayed it, with olliz's go on rev 6. The items run in the plan's priority order and are briefed after the current Phase 3 merges (`extract-cap`, `route-metric-views`, `lenient-wire`). Builders work on recorded raw-log fixtures only, and never get B2 records, B2 results or the Haiku copy. The reference is daz's script, `semantic-pharma-b3-scratch/context_size.py`. The lead copies its logic into each brief as text, with no B2 data. Every item stays inside the `eval` line budget. An item that does not fit stops for a budget ruling with olliz's go, as BLK-5 did, and never moves into `scripts/`.

**Folds, 2026-11-29T16:28Z (toq's ask):** Items 28 to 32 all own `report.py` or `context.py`, so they run one after another whatever the fold. The fold keeps the priority order and the branch limit of about 400 changed lines:

- **`context-cost`:** Item 28, metrics 1 and 2, about 300 lines. It owns `cli.py`, so it starts after `lenient-wire` merges.
- **`context-ratios`:** Items 29 and 30, metrics 7, 5, 6 and 3, about 210 lines.
- **`context-precision`:** Items 31 and 32, metrics 4 and 8, about 180 lines. If the lead finds no structured source for metric 4, the branch carries item 32 alone, and item 31 goes on the board as a design question.
- **Item 33:** Lead docs, with no branch.

Two branches would put items 29 to 32 at about 390 lines, at the limit, and would tie metric 4's open source question to metrics 7, 5, 6 and 3.

| # | Item | Owner paths | Size | Test | Tag | Waits on |
|---|---|---|---|---|---|---|
| 28 | Metrics 1 and 2: a raw-log reader as a Pydantic model that takes `usage` as a dict or a validated repr string. It gives peak context tokens per run, metadata chars against SQL result chars by tool, and cost per run split into cache write, cache read and output from each model's own price table. The report shows them per arm, and the paired D-N, D-W and N-W cost gaps reuse `_boots` and `_estimate` in `report.py` | new `src/pharma_eval/scoring/context.py`, `src/pharma_eval/scoring/report.py`, `src/pharma_eval/scoring/cli.py`, `tests/fixtures/` | 300 | recorded fixtures of both `usage` forms give the expected peak, char split and cost rows; a non-Opus record priced at Opus rates is recomputed | | Open; after `extract-cap` (owns `cli.py`) and `lenient-wire` |
| 29 | Metrics 7, 5 and 6: accuracy per 1k billed tokens and per dollar as a ratio of arm means; wasted work per run (failed SQL, retries, blocked calls); r1 and r2 agreement on the strict score | `context.py`, `report.py` | 150 | one table test over a recorded fixture | | Open; after 28 |
| 30 | Metric 3: the report shows each platform cost a record holds and names Genie, Aura and layer upkeep as not measured where no record holds them | `report.py` | 60 | a fixture with `compute_usd` None renders the not-measured line | | Open; after 29 |
| 31 | Metric 4: metadata precision, the share of context tables the SQL used. Context tables come from structured data only and SQL tables from `sqlglot` | `context.py` | 120 | a recorded fixture with a structured catalog result gives the share | | Open; the lead first checks for a structured source. If none exists, it goes on the board as a design question |
| 32 | Metric 8: small model against large on each arm, labelled as the C-12 5-question set | `report.py` | 60 | a two-model fixture gives the per-arm rows | | Open; after 31; the lead's reading of the Haiku copy waits for daz's word |
| 33 | B2 numbers: the lead runs items 28 to 32 on the archived B2 records and writes the result in `docs/b3/b2-diagnosis.md`, matching the baseline table within rounding or explaining each gap | `docs/b3/b2-diagnosis.md` | docs | the completion criteria in the plan | | Open; after each metric merges |

## Not in B3

- `builder.md` says to search with Grep, but builder sessions have no Grep tool. That file is pinned under `.claude/`, so it goes to the operator, not a branch.
- The OpenSSL link note (BLK-20) and the certifi manifest line (BLK-18) are B2 backend setup, not B3 scope.
- A local merge-queue script, which waits for B4. It would test each reviewed branch merged onto `b3` along with the branches queued ahead of it, using CI as today, and then merge them in order. That saves the repeat merge and CI run that every waiting branch needs today after each merge. It needs no app, no pull requests and no new dependency. Wiring it in changes the guard's merge rules, which is a user item that olliz reviews, so it is built offline and wired in at B4 setup. The user placed it in B4 on 2026-11-29 at about 15:55Z, after weighing it against Mergify and GitHub's merge queue. Rev 5 limits B3 to benchmark work and its four kit parts.
