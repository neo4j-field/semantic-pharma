# Brief: s-b1-schemas

**Track:** S, B-6 B1 answer schemas. **Branch:** `wp/s-b1-schemas`. **Written:** 2026-11-28T08:24:00Z by the lead.

## Goal

The new scorer can re-score B1's 180 runs at step C-1. For that it needs one typed answer schema file per B1 question, in the layout `pharma-score scores --schemas <folder>` reads. This branch adds those 20 files and one test. It is data only and changes no source file.

Read these first:

- `docs/b2/design.md` section 9.7 (B1 re-score) and sections 9.1 to 9.3 (facts, tolerances, weights, the policy break).
- `src/pharma_eval/scoring/answer_schema.py` (the `AnswerSchema` and `Fact` models), `src/pharma_eval/scoring/route.py` (`load_route_key`) and `src/pharma_eval/scoring/scoring_files.py` (`schemas`, the `<qid>.yaml` layout).
- The B1 questions in `eval/questions/questions.yaml` (14) and `eval/questions/holdout.yaml` (6), their keys in `eval/golden/golden_answers.json` and `eval/golden/holdout_answers.json`, and the B1 rule notes in `eval/golden/check_rule_changes.md`.

## Acceptance rules

1. **One file per B1 question:** `eval/b1_schemas/<qid>.yaml` exists for each of the 20 question ids in `questions.yaml` and `holdout.yaml`, and for no other id. Each file loads with `load_answer_schema` and with `load_route_key`.
2. **Keys are B1's keys:** Each file's facts carry the values of that question's entry in the B1 golden key, unchanged. The main fact or facts hold what the B1 rule scored as the answer. A value the B1 key gives as supporting detail is a `supporting` fact. Tolerances follow the B1 rule for that question: `exact` where B1 compared exactly, and `abs` or `rel` where B1 allowed a margin.
3. **Two readings:** Where a B1 rule accepts two readings of a fact, the fact's `also` holds the second reading. No other fact has `also`.
4. **One test:** One table-driven test in a new file `tests/pharma_eval/test_b1_schemas.py` checks rules 1 to 3. It checks the file set against the 20 ids, and that every file loads. It also checks that each fact key and `also` value equals the value at its place in the B1 golden entry. Write the place map in the test as data, one row per question.

## Paths

```paths
eval/b1_schemas/
tests/pharma_eval/
```

`tests/pharma_eval/` is listed whole so that the deletions under the line budget pass the fence. Add only `test_b1_schemas.py` there, and only delete lines in other files.

## Rulings already made

- **Folder:** The folder is `eval/b1_schemas/`. It is Track S data, apart from `eval/questions/`, which Track Q owns.
- **Key source:** B1 keys have no B2 `.sql` file. Set `key_source: spec` on every fact and leave out `sql`. A B1 policy question's main fact uses `key_source: policy`, with `policy_cite` naming the policy id from the B1 question. Add no new `key_source` value, because that would change source code.
- **Route key:** Leave out `route_key`. C-1 re-scores answers. B1 never had route keys, and `load_route_key` returns None for a file without one.
- **`forbidden_tables`:** Each file lists the tables the B1 question or its rule says a run must not read. Where neither names any, the list is empty.
- **Prompts:** Each fact `prompt` is neutral. It names what to extract, never the key value. Follow the style of the `prompt` examples in `docs/b2/author-examples.md`.
- **No source changes:** If a B1 rule cannot be written in the existing models, stop and report the question id and what is missing. Do not change any `.py` file under `src/`.
- **Line budget:** The eval test package is over its budget, so this branch must not raise the eval test line count. Pay for the new test with pure deletions: a test, row, assert, fixture or helper in `tests/pharma_eval/` that checks nothing another line does not already check, or that tests code no longer on b2. Do not touch `test_plan.py`, `test_bench.py` or `test_scores_report.py`, which other open branches own. Name each deleted line and the line that still covers it in your report. If you cannot pay in full, stop and report before you push. The test ratio does not apply, because the branch adds no source line.

## Docs to update

None. The module docstring of the new test says what the folder is for.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/pharma_eval/test_b1_schemas.py < /dev/null`, plus each test file you delete from.
- Push `wp/s-b1-schemas` and run `uv run python scripts/b2/ci_wait.py wp/s-b1-schemas <full sha> < /dev/null` in the background. It must exit 0.

size estimate: 460 changed lines. The 20 data files take most of them, and the size is accepted.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope, so it goes to `docs/b2/blocked.md`, not into the plan. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval/test_b1_schemas.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
