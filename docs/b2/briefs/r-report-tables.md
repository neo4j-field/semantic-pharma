# Brief: r-report-tables

**Track:** R, B-9 and C-12. **Branch:** `wp/r-report-tables`. **Written:** 2026-11-29T01:09:12Z by the lead.

## Goal

The report still lacks two tables that design section 11.4 names:

- table 15, Extractor agreement, from section 9.6 and O-28;
- table 18, the second-model side comparison, from section 12.1 and O-25.

C-12 also needs its plan file. B-9 stays open until both tables exist, and C-8 waits for B-9.

Table 15 was split out of `r-extract-sample` at 00:54:46Z. Its first version is in commit `11547ea`, which is in the history of `wp/r-extract-sample`, now on `b2`. Read it with `git show 11547ea -- src/pharma_eval/scoring/report.py tests/pharma_eval/test_scoring_cli.py` and reuse what fits.

## Acceptance rules

1. `pharma-score report` gains table 15, Extractor agreement.
   - For each fact type in the answer schema (`value`, `set`, `ranked_list` and `boolean`), it gives the number of sampled run and fact pairs. It also gives the share where the fact passes under both extractions or fails under both.
   - The two extractions are the rows in `extract.jsonl` and the rows in `extract-sample.jsonl` in the results folder. It scores both with the same fact check the scores step uses.
   - When `extract-sample.jsonl` is missing, the table says so in one line.
   - Table 15 holds counts and shares only, never a value, a key or an answer.
2. `pharma-score report` gains table 18, Second-model side comparison.
   - The second model's results are the phase `c12` folder beside this results folder, `<results-dir>/../c12/scores.csv`. Name the phase once, as a constant.
   - For each arm, the table gives the question count, the second model's run count and mean strict score, and the main model's mean strict score on the same question ids from this folder's scores.
   - When that file is missing, or the results folder is the `c12` folder itself, the table says so in one line.
   - The table says it is apart from the hypotheses. It holds counts and means only.
3. A new `eval/plans/c12.yaml` holds the following:
   - `manifest: runs-local/b2/c12-manifest.json`, `questions: []`, and `holdout_dir: /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2-sealed/run`.
   - `holdout_questions`, which lists only `scored.yaml` in that folder.
   - `harness: eval/config/sonnet/harness.yaml`.
   - One phase `c12`, with sections `[s1, s2, s3]`, arms `[W, D, N]`, seed `1795913405`, `workers: 1` and `cap_usd: 6.66`. Its 5 questions are CQ09, CQ17, CQ24, GQ04 and GQ19.
   - A two-line comment at the top naming design section 12.1 and O-25. The comment says the $20 cap is per phase, and the per-section cap is $20 over 3 sections, rounded down.
4. The tests:
   - One table-driven test for table 15: full agreement, one disagreement on one fact type, and no sample file.
   - One table-driven test for table 18: a `c12` folder beside this one, no `c12` folder, and the `c12` folder itself.
   - Extend the existing test that loads `eval/plans/b2.yaml`, so that it also loads `c12.yaml`. It checks the phase, the 3 sections, the 5 ids, the harness path and the cap, and that every `c12` id is among the `b2` phase's questions.
5. The eval source line count and the eval test line count must not rise. The line budgets are pinned in `docs/b2/approval.md`. Pay for new lines by tightening code under the paths below.
   - A tightened line keeps its behavior and its message text, and passes `ruff format`. Name each cut in the report with the reason it is safe.
   - The fast check caps test lines added at 1.2 per source line added. A rewritten line counts as added, so pay test lines with deletions where you can.
6. `scripts/live/bench.py` does not change.

## Paths

```paths
src/pharma_eval/scoring/
eval/plans/c12.yaml
tests/pharma_eval/test_plan.py
```

The test that loads `b2.yaml` is in `tests/pharma_eval/test_plan.py` (at line 92 on b2 a668089). That file is named here because it does not match the source paths above.

## Docs to update

- The `report` lines in the `src/pharma_eval/scoring/cli.py` docstring, if the inputs it reads change.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null` until it ends with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run mypy < /dev/null`, after the fast check. Put its last line in the report.
- `timeout 600 uv run pytest tests/pharma_eval/test_scores_report.py tests/pharma_eval/test_scoring_cli.py tests/pharma_eval/test_plan.py < /dev/null`, plus the test file that loads `b2.yaml` if it is another one.
- Push `wp/r-report-tables` and run `uv run python scripts/b2/ci_wait.py wp/r-report-tables <full 40-hex sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 300 changed lines. Stop and report at 400.

## Rulings already made

- **Wider cuts, 2026-11-29T01:52Z:** The branch stopped 20 eval source lines and 29 eval test lines over its base counts. The budgets are pinned, so they do not rise. The paths now cover the whole `src/pharma_eval/scoring/` folder for source cuts. For test cuts you may shorten the names of wrapped test signatures in any file under `tests/pharma_eval/`, and make other cuts there that keep each test's checks. Leave `tests/pharma_eval/test_loop_runner.py` and any prompt test alone, because `wp/s-prompt-shape` is open on the prompts. Every cut keeps its behavior and message text.
- **No new flag:** Table 18 finds the `c12` folder beside the results folder, so `report` gains no option.
- **C-12 has its own plan and manifest:** The plan names its harness, and the manifest records the plan's harness. So C-12, which uses Sonnet, cannot share the B2 manifest. The lead writes both manifests at C-8.
- **The C-12 cap:** Design 12.1 gives C-12 $20. Since `r-run-sections`, `cap_usd` is per section, so 3 sections at $6.66 stay under $20.
- **Holdout:** The 5 questions are scored questions, so only `scored.yaml` is named.
- **No live call:** The tests use simulated records. Nothing calls a model or a warehouse.
- **Never:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. Never read the sealed area or `runs-local/`. The plan file names the sealed folder, but your test loads only the plan file. Builders cannot remove untracked files, so make no probe files. Do not merge b2 until the lead asks.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 600 uv run pytest tests/pharma_eval/test_scores_report.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
