# Brief: dn-skill-groups

Branch `op/b3-dn-skill-groups`. Track: O6, the D−N rows by skill group. The lead wrote this brief at 2026-11-30T15:26Z. The merge base is the `b3` tip the builder starts from, and the builder reports it.

Pre-registration `docs/b3/preregistration.md` 1.9 governs. Read its "Test method" section, lines 141 to 156, and the "D minus N by skill group" paragraph with olliz's 4 conditions, lines 196 to 200, first. Then read `families`, `_paired`, `_boots`, `_p` and `Tags` in `src/pharma_eval/scoring/report.py`, and `tests/pharma_eval/test_b3_families.py`.

Today `_boots` resamples over all questions, and the report has no D−N rows by skill group. This branch makes the B3 bootstrap resample inside skill groups and adds the 3 descriptive group rows.

## Goal

The B3 families use the stratified bootstrap the pre-registration fixes, and the B3 report shows D minus N for each of the 3 skill groups, from slices of the same resamples.

## Acceptance rules

1. **The skill group:** Each question file gains a `skill_group` field, one of `raw-schema`, `Graph` or `Databricks`. `Tags` reads it, and it may be absent, so B2 question files still load. For a B3 folder, the one `b3_families` handles, a question with no `skill_group` raises `ConfigError` naming the question.
2. **The stratified bootstrap:** For a B3 folder, every row in the B3 families draws its resamples inside each skill group, keeping each group's count of that row's paired questions. It uses one `default_rng(SEED)` per row, as `_boots` does now, so there is no second seed stream. The p-values and ranges of the tested rows and the descriptive rows all come from these resamples. If any skill group holds fewer than 5 questions in the folder's question set, every row resamples over all questions, unstratified, as `_boots` does now. The B2 report, `build_report` and its tables, does not change.
3. **The group rows:** For a B3 folder, the report adds a table "D - N by skill group" after the B3 families table. It has one row per group, in the order raw-schema, Graph, Databricks. Each row gives the group, its paired question count, its gap and its 95% range, and the label "descriptive, about 30 per group, not tested". The gap and range come from that group's slice of A4's own stratified resamples, the same `lenient_strict` pairs A4 uses. Its pairs follow `_paired`'s leave-out rule, not `_question_means`. The rows have no p and sit outside Holm's correction. In the small-group case of rule 2, each group row reads "not computed, a group has fewer than 5 questions".
4. **The ceiling:** The ceiling and aiming note beside A1, A2 and A3 take W's `lenient_strict` mean over all of W's questions in the folder, once, not over that row's paired questions only. This is the 01:24Z review nit in the audit log's Later section.

## Tests

- Rule 1: one test that a B3 folder with a question lacking `skill_group` raises `ConfigError`, and a B2 folder without the field still builds its report.
- Rule 2: one table-driven test. Rows: groups whose values are constant inside each group, where every stratified resample keeps each group's count, so A4's range collapses to its gap; and a set with one group under 5 questions, where the range matches the unstratified `_boots` range.
- Rule 3: one test that the 3 rows come out with their counts, gaps and label, and that A4's gap and range are the same as before the group rows are built. Check it through the resamples: each resample's pooled mean equals the count-weighted mean of its 3 group slices. This is olliz's fourth condition. Add the small-group "not computed" case as a row of this test.
- Rule 4: extend `test_family_a` or add one row to an existing table, with an arm that lacks a question W has, and check the ceiling uses W's mean over all its questions.
- `test_family_a` today uses `report._p` as its own oracle. Where the stratified bootstrap changes its expected values, compute the expected p from the rule, not from `report._p`.

## Paths

```paths
src/pharma_eval/scoring/report.py
src/pharma_eval/scoring/cli.py
tests/pharma_eval/test_b3_families.py
tests/pharma_eval/test_scores_report.py
tests/pharma_eval/scores_fixtures.py
docs/pipeline.md
```

Touch no other file. In `docs/pipeline.md`, add one sentence to the **Report** bullet near line 174: for a B3 folder, the bootstrap resamples inside skill groups, and the report adds the D−N rows by skill group.

## Checks

- Run only the test files you touch, for example `timeout 900 uv run pytest tests/pharma_eval/test_b3_families.py tests/pharma_eval/test_scores_report.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- Push `op/b3-dn-skill-groups` with `git push origin op/b3-dn-skill-groups`. Then run `uv run python scripts/b2/ci_wait.py op/b3-dn-skill-groups <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

## Report

- The base SHA and the tip SHA.
- The "D - N by skill group" table from the rule 3 test.
- How the stratified draw builds its index matrix, in two or three lines.
- The four counts: fast check exit 3s, denied calls, fix rounds and `git merge b3` commits.

size estimate: 150 changed lines.

## Rulings already made

- **The field name:** The lead rules that the pool file's skill group is a `skill_group` field in each question file. The pool hash covers the question files, so the groups freeze with the pool, as pre-registration line 124 says. The pool brief in the Questions track carries the same field. This branch does not touch `scripts/b2/check_questions.py`.
- **The small group count:** "Fewer than 5 questions" counts the questions in the folder's question set, which is the frozen pool, not one row's pairs.
- **The small-group group rows:** In the small-group case, the group rows read "not computed", because an unstratified resample has no fixed group slice. Pre-registration line 132 already says a row that cannot be computed is marked "not computed", never 0 or empty.
- **Not in this branch:** The other 01:24Z nits stay under "Later": the `COLUMN` order, "peak context", the strict suffix on two-sided rows and the NaN median. So does the pre-registration 2 gap list.
- **Size stop line:** Stop and report if the diff passes 400 changed lines.
- **Merging b3:** Do not `git merge b3` unless the lead asks. If it does, its message names the `ci_wait.py` option to use. `git fetch` is denied, so a merge always uses the local `b3` ref.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Anthropic API calls, Codex calls or Aura resets.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** No Docker tests, because the full suite runs in CI. Keep the load light, and run only your own test files.
- **B2 and MAIN:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files, answer keys or run records, the B3 sealed area, or `semantic-pharma-b3-scratch/`.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-dn-skill-groups`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument and a `git grep` whose text holds the word `eval`, so use full paths. A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
