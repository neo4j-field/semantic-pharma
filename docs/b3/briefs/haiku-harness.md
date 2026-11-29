# Brief: haiku-harness

Branch `op/b3-haiku-harness`. Track: Phase 4, the "Haiku harness" item of `docs/plans/b3-plan.md`, rev 10 point 5. The lead wrote this brief at 2026-11-29T20:43Z. It goes to olliz for a quick look before the builder starts. The builder starts after `new-arms` merges into `b3`, because both branches own `config.py` and `runner.py`, and before 01:00Z.

## Goal

The weaker model in the B3 batch is `claude-haiku-5-5`. Its harness file is on main but not on `b3`. Haiku also has two price cards, chosen by the size of each call's prompt. The harness prices every call on one card, so a Haiku call over 100K tokens is priced too low. This branch brings the file in and prices each call on its own card, in the runner and in scoring metric 2.

## The price source

The live Pricing page could not be read from the lead's session. The source is the `claude-api` skill bundled with Claude Code 2.1.332, in two files:

- **`shared/models.md`, Claude Haiku 5.5:** "at $0.10 / $0.50 per MTok when the prompt is 100K tokens or fewer and $0.50 / $2.50 above that".
- **`shared/model-migration.md`, "Migrating to Claude Haiku 5.5":** "Pricing has two rate cards, chosen by prompt length: $0.10 / $0.50 per MTok input / output when the prompt is 100K tokens or fewer, and $0.50 / $2.50 when it is longer; cache reads are 0.1x the input rate, 5-minute cache writes 1.25x, and 1-hour cache writes 2x". Its checklist says "two rate cards, split at a 100K-token prompt".

From these:

| Card | Prompt size | input | output | cache_read | cache_write |
|---|---|---|---|---|---|
| Base | 100,000 tokens or fewer | 0.10 | 0.50 | 0.01 | 0.125 |
| Long | more than 100,000 tokens | 0.50 | 2.50 | 0.05 | 0.625 |

- **The cache prices:** cache_read is 0.1 times the card's input rate, and cache_write is the 5-minute write at 1.25 times. The base row matches main's file, which shows the harness uses 5-minute writes.
- **The whole call:** The source picks the card by "the prompt", so a call is priced wholly on one card. Every token of the call is priced on that card, including its output.
- **The prompt:** The source does not split the prompt by cache state. The lead's ruling is that the prompt is every input token of the call: `input_tokens + cache_read_input_tokens + cache_creation_input_tokens`. Caching changes the rate of a prompt token, not whether it is in the prompt. This is the same sum that `read_context` in `src/pharma_eval/scoring/context.py` already uses for a call's context size.
- **The line:** Exactly 100,000 tokens is on the base card, because the source says "100K tokens or fewer".
- **Sonnet:** The same source gives Claude Sonnet 5.5 one card, $2 / $10 at any prompt length. It has no long tier, so `eval/config/sonnet/harness.yaml` does not change.
- **1 MTok:** The cards are per million tokens, as every harness file is.

## Acceptance rules

1. **The Haiku file:** `eval/config/haiku/harness.yaml` is `docs/b3/inputs/haiku-harness/harness.yaml`, which is main's file at `34c012f5`, plus a `long_context` block under `prices` with the long card's four prices from the table above.
   - **Comment:** The header says the long card applies to calls whose prompt is more than 100,000 tokens, and it drops "the records undercount such calls".
   - **Optional field:** A harness file with no `long_context` loads exactly as it does today, with no long tier. The Opus and Sonnet files do not change.
   - **Test:** `load_harness_config` on the Haiku file gives both cards, and on `eval/config/harness.yaml` and `eval/config/sonnet/harness.yaml` it gives no long tier.
2. **One call's price:** One function prices one call's usage. If the prices have a long tier and the call's prompt is above 100,000 tokens, it uses the long card. Otherwise it uses the base card. The line is one named constant, `100_000`.
   - **Test:** One table-driven test on the Haiku prices covers prompts of 99,999, 100,000 and 100,001 tokens, each once uncached and once with the prompt split across input, cache read and cache write. It also has one row with the Sonnet prices above the line, which stays on the base card. Each row checks the dollar amount.
3. **The run's recorded cost:** A run's `cost_usd` is the sum of its calls, each priced by rule 2. That holds for a run that ends normally and for an attempt that fails.
   - **No change without a tier:** With prices that have no long tier, `cost_usd` is computed exactly as today, from the summed usage, so every existing cost test passes unchanged.
   - **Test:** A scripted offline run on the Haiku harness has two model calls, one above the line and one below. Its record's `cost_usd` is the sum of the two calls' prices.
4. **Scoring metric 2:** `run_cost` prices a run's model events by rule 2 when the run's model has a long tier. Without a tier it prices the end event's usage, as today.
   - **Test:** A raw log fixture in `tests/fixtures/scoring/context/` with one model event above the line and one below gives the summed cost on the Haiku prices. The existing context and report tests pass unchanged.
5. **No re-pricing:** No archived B2 or C-12 record is re-priced. No record file is rewritten, and the record schema does not change. Every B2 and C-12 fixture gives the same numbers as at your base, because Opus and Sonnet have no long tier. The fix applies to new runs only.

## Paths

```paths
eval/config/haiku/harness.yaml
src/pharma_eval/agent/config.py
src/pharma_eval/agent/cost.py
src/pharma_eval/agent/runner.py
src/pharma_eval/agent/loop.py
src/pharma_eval/scoring/context.py
src/pharma_eval/scoring/report.py
tests/pharma_eval/test_cost_tier.py
tests/pharma_eval/test_context.py
tests/fixtures/scoring/context/
```

- **`report.py`:** It may change only at its `run_cost` call, if rule 4 changes that call's arguments.
- **Out of scope:** The extraction pricing in `src/pharma_eval/scoring/cli.py` and the G4 row in `report.py` stay as they are. Extraction runs on the main harness files, which have no long tier.

## Docs

- **`docs/evaluation.md`:** The metric 2 cost line, "A run's cost is the end event's usage times the price table", gets one sentence: for a model with a long tier, each model event is priced on its own card.
- **The harness comment:** See rule 1.

## Checks

- `timeout 900 uv run pytest tests/pharma_eval/test_cost_tier.py tests/pharma_eval/test_context.py tests/pharma_eval/test_loop_runner.py tests/pharma_eval/test_scores_report.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- Push `op/b3-haiku-harness` with `git push origin op/b3-haiku-harness`. Then run `uv run python scripts/b2/ci_wait.py op/b3-haiku-harness <full tip SHA> --worktree <your worktree> < /dev/null` in the background.

## Report

- **Lines:** Give the `eval` source and test counts at your base and at your tip, and the test ratio, from the fast check.
- **Unchanged costs:** State that `test_scores_report.py` and `test_loop_runner.py` pass with no change to their existing tests.

## Budget

size estimate: 120 changed lines.

| Part | Estimate | With the 25% margin |
|---|---|---|
| `eval` source: the optional card and loader +6, one call's price +6, the runner and loop sum +5, metric 2 per event +6 | +23 | +29 |
| `eval` tests: rules 1 to 4, table-driven | +28 | +35 |
| YAML and fixtures, not counted | +40 | +40 |

- **Budget:** The `eval` budget stays `(8557, 7922)`. olliz expects `new-arms` to leave about 20 to 30 source lines. Before any code, read the counts at your base from the fast check. If the source estimate with margin does not fit, stop and report the counts, and the lead takes them to olliz. If it passes 8557 or 7922 during the work, stop and report. Do not touch `scripts/b2/fast_checks.py`.
- **Ratio:** The 1.2 test ratio applies. Keep the tests table-driven. If the ratio still fails, do not cut tests to fit. Report the counts.

## Rulings already made

- **The prompt sum and the line:** These are the lead's reading of the source above. olliz reviews them.
- **One tier field:** The tier is the optional `long_context` card plus the one named constant. There is no per-file threshold setting.
- **Sonnet unchanged:** Sonnet 5.5 has one card in the same source, so its file stays as it is.
- **Offline only:** No live calls, no gateway calls and no live dry run.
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
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-haiku-harness`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument, so use a full path such as `eval/config/haiku/harness.yaml`. A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
