# Brief: new-arms

Branch `op/b3-new-arms`. Track: Phase 4, the "Harness code" item of `docs/plans/b3-plan.md`, for the arms in `docs/b3/benchmark-design.md`. The lead wrote this brief at 2026-11-29T19:35Z. olliz gave GO at 20:25Z, with MUST A (rule 4) and MUST B (rule 2) and SHOULDs C (Report) and D (rule 3) folded in below. The builder starts after `uc-context` merges into `b3`. `eval-budget-3` is not needed, so see Budget.

## Goal

The harness runs B2's three arms, W, D and N. The B3 batch runs 7 arms on each model. This branch adds the other four as harness config and wiring:

- **T:** tuned D;
- **K:** knowledge only;
- **G:** Genie only;
- **R:** graph only.

Each new arm then passes an offline dry run on both models. The scoring and report rows for the new hypotheses are a later brief, after seq reviews `docs/b3/preregistration.md`.

## Arms cut to 5 (operator, toq, 20:35Z)

The user cut G and R. The arms are W, D, T, N and K. This section overrides the rules below wherever they name G or R. olliz's MUSTs of 20:45Z, relayed by toq at 20:47Z, are folded in.

- **Rule 1:** `Arm` gains only `T` and `K`. The schema names 5 arms.
- **Rule 2:** `arms.yaml` gets only the T and K entries. The W, D and N pins stay.
- **Rule 3:** Rule 3 goes, with SHOULD D. There is no `base_tools` field. Every arm keeps its base tools, and `build_registry` and `arm_services` stay as they are.
- **Rule 6:** The sets are `DATABRICKS_LAYER_ARMS = {D, T}` and `NEO4J_ARMS = {N}`. The table test covers 5 arms.
- **Rule 7:** The dry run covers 5 arms on the two harness files named there, with 5 records a run. The Haiku harness comes in a later branch.
- **Rule 8:** `test_supply_demo_fence.py` stays exactly as it is at the base, because T and K keep `run_sql`. It is out of the paths.
- **No dead code:** Any test or code already written for G, R or `base_tools` is removed in this branch. No dead enum value stays.
- **Unchanged:** The rule 2 pins of W, D and N, MUST A, rule 8 and SHOULD C stand. SHOULD D lapses.
- **Docs:** The `arms.yaml` header names 5 arms and no `base_tools`.
- **Size:** The estimate drops by about the rule 3 share. `eval` source must fit 8557 at the merge tip. The report gives the new `eval` counts.

## Acceptance rules

1. **Arm ids:** `Arm` in `src/pharma_eval/records.py` gains `T`, `K`, `G` and `R`.
   - The `arm` enum and its description in `contracts/results.schema.json` name all 7.
   - A C4 record for each new arm validates, and the existing B2 record tests still pass unchanged.
2. **The arms file:** `eval/config/arms.yaml` gets four new entries. Each has its own prompt name, because `_tool_paragraph` needs one arm per prompt name.
   - **T:** prompt `databricks_tuned`, with arm D's tools in the same order, plus `uc_get_context`.
   - **K:** prompt `knowledge`, with no tools of its own.
   - **G:** prompt `genie`, with `genie_ask` only and `base_tools: false`.
   - **R:** prompt `graph`, with N's three tools only and `base_tools: false`.
   - **Tuned file:** `eval/config/tuned-d/arms.yaml` is removed, because T replaces it. The tuned test in `tests/pharma_semantic_databricks/test_tools.py` now checks that T's tools are D's tools plus `uc_get_context`, in the same order.
   - **B2 arms unchanged:** The base-file sha256 pin in that test changes, because the file changes. In its place, the test pins two things to constants taken at your `b3` base, for each of W, D and N:
     - the system prompt sha256, rendered from the new file;
     - the whole arm entry as loaded, as the sha256 of its canonical JSON (`json.dumps(..., sort_keys=True)` of the loaded entry). This covers the tool list, its order and every other field, not only the prompt. A new field such as `base_tools` must leave these three hashes as they were at the base, so take care how its default appears in the dump.
     The arms are what B2 ran, so none of this may move.
3. **No base tools for G and R:** `ArmConfig` gets `base_tools: bool = True`, read from `arms.yaml`.
   - With `false`, `build_registry` registers only the arm's own tools, and the prompt's tool paragraph lists only them.
   - `arm_services` adds `DATABRICKS_SQL` for the base tools only when the arm has them. So R needs no SQL service.
   - **Test:** One table-driven test covers all 7 arms. It checks each registry's tool names and each arm's services. It also checks that G's and R's rendered prompts name no tool their registry lacks.
4. **K's knowledge text:** K's system prompt is W's prompt with one fixed header line and the knowledge text, placed after the tool paragraph and before the final answer block.
   - **What the text holds:** It holds each YAML file that `load_knowledge()` reads, in sorted path order, each under a `# <file name>` line.
   - **How it is made:** Each file is read with `yaml.safe_load` and written back with `yaml.safe_dump(sort_keys=False)`. This drops the comments. The keys `implementation_note` and `auditor_flags` are removed wherever they appear. The policy file says neither arm compiles or returns those keys, so the text holds only what both layers serve.
   - **The open gaps are left out:** K's text also leaves out each item that a layer does not serve yet. One named constant in `src/pharma_eval/agent/prompts.py` holds the fnmatch patterns of those items, as `<field>:<key>` ids in the form the item parity test builds from `load_knowledge()`. Today they are the 8 distinct patterns in `open_gaps` in `tests/pharma_semantic_databricks/knowledge_parity/item_parity.yaml`: the four `platforms`, `roles`, `standards` and `teams` wildcards and four `warehouse_metadata` tables. An item that matches a pattern is dropped whole from K's text. A table key in the YAML file holds a `${...}` catalog placeholder, so match it the way `load_knowledge()` resolves it.
   - **Hash:** K's records carry `layer_snapshot` = `"sha256:"` plus the sha256 of the text. The pre-registration names this hash.
   - **Test:** It checks five things.
     - Every policy `text` from `load_knowledge()` appears in K's prompt.
     - No `implementation_note` or `auditor_flags` value appears.
     - The constant equals the set of `pattern` values in `item_parity.yaml`'s `open_gaps`, so the two cannot drift. When backlog 19 lands later, both empty together.
     - No main text of an excluded item appears in K's prompt. The main text field of each kind is in that file's `main_text`.
     - Two renders give the same hash.
5. **K is fenced like W:** `auditor_flags.arms` in `semantic/shared/knowledge/policies.yaml` becomes `[W, N, K]`. K's `run_sql` then refuses the semantic catalog, as W's does.
   - **Test:** The test runs K's `run_sql` on a statement that names the semantic catalog and checks that it is refused.
   - **No layer change:** This is the only knowledge edit. See Report.
6. **Per-arm setup:** Two named frozensets go in `records.py`: `DATABRICKS_LAYER_ARMS = {D, T, G}` and `NEO4J_ARMS = {N, R}`. They replace each `is Arm.DATABRICKS`, `in arms` and `is Arm.NEO4J` check in `src/pharma_eval/agent/cli.py` and `runner.py`. That covers:
   - the governance check;
   - `configure_arm_d`;
   - the all-roles `DATABRICKS_SQL` need;
   - the Neo4j graph and its need;
   - which arms record the D layer snapshot.
   K records its knowledge hash. W, N and R record `"none"`.
   - **Test:** One table-driven test covers all 7 arms. It checks `run_needs` and each arm's `layer_snapshot`.
7. **Offline dry run on both models:** `pharma-eval dry-run` gains `--harness`, a path that defaults to `<config-dir>/harness.yaml`. It mirrors `Plan.harness` and is the one new option. `--arms` takes every `Arm` value.
   - **Test:** The test runs the dry run for all 7 arms twice, once with `eval/config/harness.yaml` and once with `eval/config/sonnet/harness.yaml`. Each run must write 7 valid C4 records, and each record's `model` must be the model in its harness file.
8. **The B2 arms stay the default (lead ruling, 20:26Z):** `records.py` gets one ordered tuple, `B2_ARMS = (W, D, N)`, beside the sets in rule 6.
   - **Report:** Each `for a in Arm` loop in `src/pharma_eval/scoring/report.py` uses `B2_ARMS` instead. There are about 12, at lines 381 to 637 at the base. `UNSEEN` keeps its three keys. No other line in `report.py` changes, and no other scoring file changes. The rows for the new arms stay in the later scoring brief.
   - **Dry run:** The default `--arms` of `pharma-eval dry-run` is `B2_ARMS`, so a plain dry run writes W, D and N records as it does today.
   - **Existing tests:** Two test files change on the test side only, with no new test:
     - `tests/pharma_eval/test_plan.py` compares the plans' arms with `list(B2_ARMS)`;
     - `tests/pharma_eval/test_loop_runner.py::test_dry_run_cli` compares with `set(B2_ARMS)`.
   - **Proof:** `tests/pharma_eval/test_scores_report.py` passes with no change to that file. There is no archived B2 replay test, so that file is the replay check here. The lead's item 33 run reproduced B2's report on `b3` at your base.

## Paths

```paths
src/pharma_eval/records.py
src/pharma_eval/agent/config.py
src/pharma_eval/agent/arm_tools.py
src/pharma_eval/agent/prompts.py
src/pharma_eval/agent/cli.py
src/pharma_eval/agent/cli_options.py
src/pharma_eval/agent/runner.py
contracts/results.schema.json
eval/config/arms.yaml
eval/config/tuned-d/arms.yaml
semantic/shared/knowledge/policies.yaml
src/pharma_eval/scoring/report.py
tests/pharma_eval/test_new_arms.py
tests/pharma_eval/test_plan.py
tests/pharma_eval/test_loop_runner.py
tests/pharma_semantic_databricks/test_tools.py
tests/pharma_eval/test_sql_guard.py
```

- **Added at 20:50Z:** `tests/pharma_eval/test_sql_guard.py` is added for one assertion only. `test_the_fence_comes_from_policies_yaml` changes from `{"W", "N"}` to `{"W", "N", "K"}`, because rule 5 adds K to the fence. Nothing else in that file changes.

## Docs

- **Header comment:** The header comment of `eval/config/arms.yaml` names the 7 arms and `base_tools` in one line each.
- **Docstring:** The `prompts.py` module docstring gets one sentence on K's knowledge text.

## Checks

- `timeout 900 uv run pytest tests/pharma_eval/test_new_arms.py tests/pharma_eval/test_tools.py tests/pharma_eval/test_policy_fairness.py tests/pharma_eval/test_loop_runner.py tests/pharma_semantic_databricks/test_tools.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- Push `op/b3-new-arms` with `git push origin op/b3-new-arms`. Then run `uv run python scripts/b2/ci_wait.py op/b3-new-arms <full tip SHA> --worktree <your worktree> < /dev/null` in the background.

## Report

- **No layer change, proven:** Run `compile_all` for the D layer and the N layer once on your `b3` base and once on your tip, each into folders in scratch. Diff them once. State that the output is byte-identical. If it is not, stop and report, because the `policies.yaml` edit must not reach either layer.
- **No scoring change, proven:** Run `tests/pharma_eval/test_scores_report.py` alone and give its result. Rule 8 says why this file is the replay check. It shows that neither the `B2_ARMS` swap nor the `policies.yaml` edit changes scoring.
- **Lines:** Give the `eval` source and test counts, and the test ratio, from the fast check.
- **K's text:** Give the text's size in characters and its hash. Give no part of the text itself.

## Budget

size estimate: 285 changed lines.

| Part | Estimate | With the 25% margin |
|---|---|---|
| `eval` source: the enum and arm sets +8, `base_tools` +5, K's text and prompt +20, the open gaps filter +8, the per-arm setup +15, `--harness` +4 | +60 | +75 |
| `eval` tests: rules 1 to 7, each table-driven, with the gap checks | +70 | +87 |
| `semantic` tests: the moved tuned test and the prompt and entry pins, warn-only | +20 | +25 |
| YAML and JSON, not counted | +40 | +40 |

- **Budget:** The `eval` budget stays `(8557, 7922)`. olliz ruled that this branch may use the headroom the four metric branches left, about 85 source and 187 test lines at the `b3` count. If `eval` source passes 8557 or tests pass 7922, stop and report the counts. Do not touch `scripts/b2/fast_checks.py`.
- **Ratio:** The 1.2 test ratio applies. Keep the tests table-driven. If the ratio still fails, do not cut tests to fit. Report the counts, and the lead takes them to olliz.

## Rulings already made

- **One arms file:** All 7 arms live in `eval/config/arms.yaml`, so one `--config-dir` dry run covers them. The W, D and N prompt pins in rule 2 keep B2's arms as they were. This is the lead's call. olliz reviews it.
- **Arm letters:** The new arms are `T`, `K`, `G` and `R`, so run ids keep one letter for each arm.
- **Same prompt base:** All 7 arms use B2's `BASE_TEMPLATE` and final answer block, as the design file says. G and R get no new prompt wording beyond their tool paragraph.
- **The lead's call on K's layer snapshot:** It reuses `layer_snapshot`, so the hash needs no new record field.
- **K and the open gaps (olliz MUST A, 20:25Z):** K gets what both layers serve today, so K's text leaves out the `open_gaps` items, as rule 4 says. Backlog item 19 moves into the tuned layer plan, with its redeploy After B3. That replaces the earlier ruling not to filter K's text.
- **B2 arms pinned whole (olliz MUST B, 20:25Z):** Rule 2 pins each W, D and N entry and its prompt.
- **Out of scope:** These belong to later briefs:
  - the scoring and report rows;
  - the arm mapping in `pharma_eval.scoring` (`context.py`, `route.py`, `scoring_files.py`, and `report.py` beyond rule 8);
  - plan files for the batch;
  - any live dry run.
  The B2 report must still come out the same. Rule 8's `B2_ARMS` swap keeps it so.
- **Rule 2's hash (lead, 20:26Z):** Hash each W, D and N entry as `yaml.safe_load` reads it from `arms.yaml`, with `json.dumps(entry, sort_keys=True)`. Then the `base_tools` default never enters the hash. This is the builder's plan, and the lead accepts it.
- **Offline only:** There are no live calls, no layer changes, no redeploy and no live dry run.
- **No new dependency:** If one seems needed, stop. That is a hard limit.
- **Merging b3:** Do not `git merge b3` unless the lead asks. `git fetch` is denied, so a merge always uses the local ref: `git merge b3`.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name. Write the failing tests first and commit them before the code.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** No Docker tests, because the full suite runs in CI. Keep the load light, and run only the test files named above.
- **B2 and MAIN:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files, answer keys or run records, the B3 sealed area, or `semantic-pharma-b3-scratch/`.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-new-arms`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument, so use a full path such as `eval/config/arms.yaml`. A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
