# Brief: r-extract-sample

**Track:** R, B-9, extractor agreement. **Branch:** `wp/r-extract-sample`. **Written:** 2026-11-29T00:37:04Z by the lead.

## Goal

Design section 9.6 and slot O-28 say a second model extracts a seeded sample of runs, and report table 15 gives the agreement rate per fact type. The second extraction never changes a score. The sample is 24 runs per section, 8 per arm, drawn with the phase's question order seed. The second model is Sonnet 5.5. Design section 11.4 says the report code builds every table on simulated scores before the tag. Today no code draws the sample, and the report has no table 15.

## Acceptance rules

1. `pharma-score extract` takes an optional `--sample <plan file>`. With it, the command draws, for each phase in the plan, each section of the phase and each arm, 8 of the latest runs that need extraction, with `random.Random(phase.seed)` over the run ids in sorted order. A group with fewer than 8 such runs gives all of them. It extracts only the drawn runs that have no row yet, and it writes the rows to `extract-sample.jsonl` in the results folder, in the same shape as `extract.jsonl` rows, `model` field included. It never reads or writes `extract.jsonl`. `--max-calls` and `--config-dir` work as they do today. Two runs on the same records draw the same runs.
2. A new harness file `eval/config/sonnet/harness.yaml` holds the Sonnet 5.5 settings for `--config-dir eval/config/sonnet`: model `claude-sonnet-5-5`, endpoint `system.ai.claude-sonnet-5-5` and prices per million tokens of input 2.0, output 10.0, cache_read 0.10 and cache_write 2.50. Every other field matches `eval/config/harness.yaml`.
3. `pharma-score report` gains table 15, Extractor agreement. For each fact type in the answer schema (`value`, `set`, `ranked_list` and `boolean`) it gives the number of sampled run and fact pairs and the share where the fact passes under both extractions or fails under both. It scores both extractions with the same fact check the scores step uses. When `extract-sample.jsonl` is missing, the table says so in one line. Table 15 holds counts and shares only, never a value, a key or an answer.
4. Tests on simulated records, with no model call:
   - One table-driven test for the draw: the group sizes, a group under 8, the same draw twice, and no row in `extract.jsonl`.
   - One table-driven test for table 15: full agreement, one disagreement on one fact type, and no sample file.
   - One test that the Sonnet harness file loads and its prices are the ones above.
5. The eval source line count and the eval test line count must not rise. The line budgets are pinned in `docs/b2/approval.md`. Pay for new lines by folding or removing code under `src/pharma_eval/scoring/` that this change makes redundant, or by tightening code under the paths below. A tightened line keeps its behavior and its message text and passes `ruff format`. Name each cut in the report with the reason it is safe.
6. `scripts/live/bench.py` does not change. It forwards `extract --sample ...` as is.

## Lead ruling, 2026-11-29T00:41:58Z, Stage mypy fix

The stage O7 push, b2 cc2b36f, is red only on Stage mypy, in CI run 46207434357. The 6 errors are in paths this branch owns, so the fix comes here and not in a separate branch:

```text
src/pharma_eval/scoring/auditor.py:338: error: Incompatible types in assignment (expression has type "frozenset[str]", variable has type "tuple[Any | None, Any | None]")  [assignment]
src/pharma_eval/scoring/auditor.py:339: error: Argument "names" to "replace" of "SemanticFence" has incompatible type "tuple[Any | None, Any | None]"; expected "frozenset[str]"  [arg-type]
src/pharma_eval/scoring/report.py:541: error: Incompatible types in assignment (expression has type "list[RunRecord]", variable has type "Path")  [assignment]
src/pharma_eval/scoring/report.py:543: error: "Path" has no attribute "__iter__" (not iterable)  [attr-defined]
src/pharma_eval/scoring/report.py:549: error: "Path" has no attribute "__iter__" (not iterable)  [attr-defined]
src/pharma_eval/scoring/report.py:549: error: Argument 1 to "len" has incompatible type "Path"; expected "Sized"  [arg-type]
```

7. Fix these errors with the least change, keeping behavior. The likely cause is one name reused for two types. After the fast check, run `timeout 900 uv run mypy < /dev/null` and put its last line in the report. It must end `Success: no issues found`.

## Lead ruling, 2026-11-29T00:54:46Z, scope split

The branch cannot meet rule 5 within its size, so the lead splits it:

- **Rule 7 moves out:** The mypy fix goes to its own branch, `wp/r-mypy-fix`.
- **Rule 3 moves out:** Table 15 moves to a later report branch with table 18. Drop the table 15 test from rule 4 too.
- **Two files return to b2:** Make `src/pharma_eval/scoring/auditor.py` and `src/pharma_eval/scoring/report.py` match the `b2` versions in a new commit, and do not touch them again. Drop `FactType` and every other table 15 line.
- **The rest stays:** Rules 1, 2, 4 (the draw test and the Sonnet harness test), 5 and 6, and both doc lines.
- **Stop line:** Stop at 400 changed lines.
- **The test ratio:** The fast check caps the test lines added at 1.2 per source line added. Pay test lines with deletions where you can, because a rewritten line counts as added.

## Paths

```paths
src/pharma_eval/scoring/
eval/config/sonnet/harness.yaml
docs/pipeline.md
docs/runbooks/eval-and-teardown.md
```

## Docs to update

- The `pharma-score` usage lines in the `src/pharma_eval/scoring/cli.py` docstring.
- `docs/pipeline.md` and `docs/runbooks/eval-and-teardown.md`, with one line each for the sample extraction.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null` until it ends with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 600 uv run pytest tests/pharma_eval/scoring < /dev/null`.
- Push `wp/r-extract-sample` and run `uv run python scripts/b2/ci_wait.py wp/r-extract-sample <full 40-hex sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 250 changed lines

## Rulings already made

- **One flag:** The sample is a flag on `extract`, not a new subcommand, because `bench.py` allows only the four `pharma-score` steps, and a change to a merged live body is a stop.
- **The model comes from the config folder:** The lead passes `--config-dir eval/config/sonnet`. The code names no model.
- **The gateway check is live:** Whether the gateway serves Sonnet 5.5 is checked on the first live sample call, not in this branch.
- **Table 18 is not here:** The second-model side comparison comes in a later branch.
- **No live call:** The tests use simulated records and a fake client. Nothing calls a model or a warehouse.
- **Never:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. Never read the sealed area or `runs-local/`. Builders cannot remove untracked files, so make no probe files. Do not merge b2 until the lead asks.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope. The lead decides it and logs the call on the board. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 600 uv run pytest tests/pharma_eval/scoring < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
