# Brief: s-extract

**Track:** S, steps B-6 and B-7 of proposal section 9, part 2: the extractor. **Branch:** `wp/s-extract`. **Written:** 2026-11-28T05:37:55Z by the lead.

## Goal

Add the blind extractor that turns a run's final answer into the values `score_run` in `src/pharma_eval/scoring/compare.py` compares. Pay for it by deleting the B1 grader, the `pharma-score grade` command and the run facts that only the grader reads (proposal section 6, row "Grader, checker remnants, replay").

This branch is the extractor as a library. The command that reads the B2 question files, extracts each run and feeds `score_run` into `scores.csv` is the next Track S branch, `s-scores`. It also adds the extractor model id to the manifest (O-27), because `src/pharma_eval/agent/manifest.py` belongs to an open Track R branch. Until then `pharma-score scores` keeps reading the B1 `grades.jsonl` files that exist on disk.

Read these first. They are the spec:

- `docs/b2/design.md` section 9.1 "Extraction", section 9.2 "Compare" and section 10.2 "Extraction failures".
- `docs/plans/fix-benchmarking.md` section 5, the bullets "Neutral prompts", "Extract" and "Quote check".
- `src/pharma_eval/scoring/compare.py`, `src/pharma_eval/scoring/answer_schema.py` and `src/pharma_eval/scoring/grader.py`.
- `src/pharma_eval/agent/llm.py` for `LLMClient`, `LLMResponse`, `LLMError` and `LLMRequestError`. Do not change it.

## Acceptance rules

1. **One blind call:** `Extractor.extract(answer, schema)` makes one `LLMClient.create` call with `output_format={"type": "json_schema", "schema": ...}` and tags `{"role": "extractor"}`. The request gives each fact by position (`f1`, `f2`, ...) with its neutral prompt and type, plus the scrubbed answer. It never holds a fact's name, key, tolerance, weight, key source, `sql` or `policy_cite`. Code maps the positions back to fact names. Test: one table of schemas, each asserting that no name or key of that schema appears anywhere in the request, and that the request holds each prompt.
2. **Typed reply:** The reply is checked with a Pydantic model: per position, `given` (bool), `value` (the fact type's value, or null) and `quote` (text). Returns a frozen dataclass with the values by fact name (`Mapping[str, KeyValue | None]`, the shape `score_run` takes), the names that failed the quote check, the number of calls and the summed `Usage`.
3. **Not given:** A `value` or `ranked_list` fact that is not given becomes `None`. A `boolean` fact that is not given becomes `False`. A `set` fact that is not given becomes `[]`, so a `[]` key holds when the answer names no member (ruling below). Test: one table over the four types.
4. **Quote check:** Each given value needs a non-empty quote that appears word for word in the scrubbed answer, after both sides collapse each run of whitespace to one space. Nothing else is normalized. A `False` boolean and an empty set need no quote. Test: one table with a quote that appears, one off by a word, one that differs only in whitespace, an empty quote, a `False` with no quote and a `[]` with no quote.
5. **E1 infra error:** An `LLMError` is retried up to 2 more times. On the third failure `extract` raises an error that says the run stays unscored, so the caller writes no score for it. An `LLMRequestError` is not retried and passes through. Test: one table with 1, 2 and 3 failures.
6. **E2 quote not found and E3 schema invalid:** When any given value fails the quote check, or the reply does not fit the reply model, the whole extraction runs once more. After that retry, a value whose quote still fails counts as not given, as in rule 3, and its fact name is in the returned failed names. A reply that still does not fit makes every fact not given and every name failed. Test: one table over E2 fixed on retry, E2 still failing, E3 fixed on retry and E3 still failing, with the call count in each row.
7. **Number members:** In `compare.py`, a `set` or `ranked_list` member that is a number compares by value, so `[1]` holds against `[1.0]`. Text members still trim and case-fold. Extend the existing `fact_holds` table test with these rows.
8. **Grader gone:** Delete `Grader`, `GradeResult`, `clamp_score`, `GraderError`, `GRADER_SYSTEM`, `GRADER_TAGS`, `DEFAULT_GRADER_DIR` if nothing else reads it, and then `grader.py` itself. Move `Scrubber` into `src/pharma_eval/scoring/extract.py`, keeping its `eval/grader/scrub.yaml` file, and move `VERDICTS` into `scores.py`, its only reader. Delete `eval/grader/grader_prompt.md` and `eval/grader/grader_schema.json`. In `cli.py`, delete `cmd_grade`, `_grader`, `_grade_row`, the `grade` subparser and `_messages_client` if nothing else calls it. In `sql_facts.py`, delete `run_facts`, `RunFactKey` and every helper that has no caller after that. Keep `sql_cap` and `sql_reads_table`. Delete or cut the tests of what goes, and move each kept test that called `grade` to write its `grades.jsonl` rows directly. No caller of a deleted name may remain in `src/`, `tests/` or `scripts/` outside `scripts/runs/`.

## Paths

```paths
src/pharma_eval/scoring/extract.py
src/pharma_eval/scoring/grader.py
src/pharma_eval/scoring/compare.py
src/pharma_eval/scoring/cli.py
src/pharma_eval/scoring/scores.py
src/pharma_eval/scoring/sql_facts.py
src/pharma_eval/scoring/scoring_files.py
eval/grader/grader_prompt.md
eval/grader/grader_schema.json
eval/grader/scrub.yaml
pyproject.toml
```

**Round 1 widening (lead, 2026-11-28T06:08:23Z):** `pyproject.toml` is added only to delete the entries that name deleted files: the mypy `ignore_errors` override for `tests.pharma_eval.test_grader` and the ruff ignore for `src/pharma_eval/scoring/grader.py`. No other `pyproject.toml` line changes.

The fast check adds the matching test folders. Tests for the extractor go in `tests/pharma_eval/test_extract.py`, made from what is left of `tests/pharma_eval/test_grader.py` (the scrubber tests move there). Do not touch `pyproject.toml`, `src/pharma_eval/agent/`, `src/pharma_eval/records.py` or `scripts/runs/`. `scripts/runs/benchmark-phase.sh` is the B1 runner and still names `grade`; Track R replaces it with `pharma-bench`, so leave it and the fakes its tests use. If the fast check's import contracts or mypy settings need a `pyproject.toml` line for the new module, stop and report it.

## Line budget

The eval package is far over its budget, about 8,300 source lines against 3,400. The fast check fails a branch that raises the package's source count, and the test ratio allows at most 1.2 added test lines per added source line. This branch must lower the source count: the deletions in rule 8 are well over the extractor's size. Report the source count before and after.

size estimate: 900 changed lines (about 200 added, about 700 deleted; the deletions are the names in rule 8)

## Docs to update

The module docstrings of `extract.py`, `cli.py`, `compare.py` and `sql_facts.py`. The `cli.py` usage lines lose `grade`. No docs under `docs/`.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Push `wp/s-extract` and run `uv run python scripts/b2/ci_wait.py wp/s-extract <full sha> --worktree <your worktree> < /dev/null` in the background. It must exit 0.

## Rulings already made

- **Empty sets:** Design 9.1 says an empty set the extractor reports as not given needs no quote. So for a `set` fact, not given and `[]` are the same value, and an empty-set key holds when the answer names no member. This settles the s-compare round 2 Later item on `[]` keys.
- **Number sets:** Numbers in a set or ranked list compare by value. This settles the s-compare round 2 Later item on `[1]` against `[1.0]`.
- **Whitespace:** "Word for word" allows only whitespace runs to collapse. Markdown marks, quotes and case must match.
- **Model:** The extractor uses whatever model the `LLMClient` it is given calls. The manifest field (O-27), the command and the second-model agreement sample (O-28) are later Track S branches.
- **No live call.** Tests use the existing scripted fake LLM in the test helpers.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope, so it goes to `docs/b2/blocked.md`, not into the plan. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test. A review fix extends an existing test.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval/test_extract.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
- Make no probe or scratch files in your worktree. Builders cannot delete untracked files. Every file you create must be one you commit.
- Do not merge `b2` again when it has moved only by docs commits. The lead can merge a branch that lacks only docs-only `b2` commits.
