# Brief: b3-similarity-check

Branch `op/b3-similarity-check`. Track: B3 plan step 3.2, the pool's text similarity check. The lead wrote this brief on 2026-12-06.

## Goal

B3's question pool, `PQ01` to `PQ90`, must not repeat a question that agents or layers have already seen. A new script, `scripts/b2/similarity.py`, compares each pool question's text with the following sources:
- **B2's questions:** These are the files under `docs/b2/questions/schemas/` on the git ref `b2`. The script reads them itself with git. They are not in the `b3` tree.
- **The dev set:** These are the calibration questions `KQ01` to `KQ60` in the author's question folder.
- **The pool itself:** Each pool question is compared with every other pool question.
- **The decision memory:** This is `semantic/shared/knowledge/reference/prior_decisions.json`.

It prints ids and numbers only, and never a line of question text, because the inputs are sealed. The lead runs it, and seq reviews its output and rules on each flagged pair.

## Acceptance rules

1. **Usage:** `uv run python scripts/b2/similarity.py --questions <folder> < /dev/null`. The folder holds one `<id>.yaml` file per question.
   - **Dev and pool files:** The script reads `KQ*.yaml` as the dev set and `PQ*.yaml` as the pool, and ignores every other file.
   - **Dropped files:** A pool file with `dropped: true` is skipped.
   - **Text field:** From each question file, it reads only the `question` field and the optional `dropped` field. Use a small pydantic model that ignores every other field.
2. **B2's questions:** The script lists the files with `git ls-tree -r --name-only b2 -- docs/b2/questions/schemas/` and reads each with `git show b2:<path>`, both run in the repo root. It uses the same model as rule 1. The ref and the folder are module constants.
3. **Two signals per pair:** For each pair, the script normalizes each `question` text to words with the same lowercasing and word pattern that `_shingles` in `src/pharma_eval/scoring/holdout_audit.py` uses. It then computes two numbers:
   - **ratio:** `difflib.SequenceMatcher(None, words_a, words_b, autojunk=False).ratio()`
   - **shingles:** the count of shared 6-word shingles, from `_shingles`. Import `_shingles` and `_holds`. Do not copy them.
4. **Decision memory:** For each pool question, the script compares the `question` and `answer` fields of each `prior_decisions.json` entry by shingles and whole words only, with no ratio. A shared 6-word shingle counts as a hit. So does the decision's whole `question` or `answer` text held in the pool question, by `_holds`. The module docstring names the fields compared on each side.
5. **What is compared:**
   - **Dev questions:** Each dev question is compared with B2's questions. Dev questions are never flagged. Their lines give the numbers that set the ratio line.
   - **Pool questions:** Each pool question is compared with B2's questions, every dev question, every other pool question and the decision memory.
6. **Flags:** A pool pair is flagged when its ratio is at or above `RATIO_LINE` or it shares at least one shingle. A decision hit is flagged too.
   - **The ratio line:** `RATIO_LINE` is a module constant. Set it to `0.6` for now, with a comment that says it is provisional. The lead sets the final value from the dev set's numbers against B2, and logs the reason, in a fold-in commit on this branch. A test pins the constant's value.
7. **Output:** Print one line per dev and pool question in id order: `<id> nearest <other id> ratio <r> shingles <n>`. `<r>` has 3 decimals. The nearest match is the one with the highest ratio, with ties broken by the lower id.
   - **Flag lines:** After those lines, print one sorted line per flagged pair: `flag <pool id> <other id> ratio <r> shingles <n>`. A decision hit prints `flag <pool id> prior_decisions:<decision id> shingles <n> whole <0 or 1>`.
   - **No text:** Print no question text, answer text, word or shingle.
8. **Exit codes:** The codes follow `scripts/b2/leak_scan.py`:
   - **0:** no flag
   - **1:** any flag
   - **2:** it cannot run. The exit 2 message names only the path or the git ref, never file content. Cases: the folder is missing, it has no `PQ` and no `KQ` file, a file fails to parse, or a git command fails.
9. **Fixture test for B2's questions:** One test builds a temp git repo with a `b2` branch that holds two small fixture files under `docs/b2/questions/schemas/`, plus a `b3` branch checked out without them. It shows that the script reads B2's questions from the ref, and that a missing ref gives exit 2. Point the script at the temp repo by monkeypatching its root constant.
10. **The guard allows the run:** One test loads `.claude/hooks/guard_rules.py`, the way `tests/scripts/test_b3_bootstrap.py` does. It checks that the lead tree may run `timeout 300 uv run python scripts/b2/similarity.py --questions <an absolute folder> < /dev/null`. Read the guard only. Never change it.

Put the signal and flag cases in one table-driven test: an exact copy, a light rewording, an unrelated question, a shared 6-word run, a decision copy and a dropped pool file. All test questions are invented fixture text.

## Paths

```paths
scripts/b2/similarity.py
tests/scripts/test_similarity.py
```

Touch no other file.

## Checks

- `timeout 900 uv run pytest tests/scripts/test_similarity.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- **Full mypy before you return:** Run `timeout 900 uv run mypy < /dev/null` after the fast check. It must end with `Success: no issues found`. Put its last line in your report.
- Push `op/b3-similarity-check` with `git push origin op/b3-similarity-check`. Then run `uv run python scripts/b2/ci_wait.py op/b3-similarity-check <full tip SHA> --worktree <your worktree> < /dev/null` in the background.

## Report

- The base SHA and the tip SHA.
- The last line of full mypy.
- The fast check's diff line.
- The four counts: fast check exit 3s, denied calls, fix rounds and `git merge b3` commits.

size estimate: 230 changed lines, about 100 source and 130 test.

## Ratio

The 1.2 test ratio applies. If the honest tests need more than 1.2 test lines per source line, but no more than 20 extra test lines, commit and report it. The lead may waive up to 20 test lines. Do not pad the source or pack the tests to pass the ratio.

## Rulings already made

- **One field:** The script compares only the `question` field of question files. Readings, keys and SQL are not shown to the answering agents.
- **No run on real data:** You never run the script on the author's folder or on the real `b2` ref. Your tests use fixtures only. The lead runs it, and seq checks the script before its first run.
- **No new option:** Add no flag or setting beyond `--questions`.
- **Fold rule:** A small follow-up, such as a type fix, a test trim, a ratio fix or the final `RATIO_LINE`, folds into this branch.
- **Merging b3:** Do not `git merge b3` unless the lead asks. `git fetch` is denied, so a merge always uses the local `b3` ref.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/b3/b3.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits

- **Offline only:** Make no live calls, paid calls, deploys or grants. Do not use Genie, the warehouse, the AI Gateway, the Anthropic API or Codex, and do not reset Aura.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** Run no Docker tests, because the full suite runs in CI. Keep the load light, and run only the test file named above.
- **B2 and MAIN:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions.
- **Sealed and scratch:** Never read B2's sealed folder, question files, answer keys or run records. That includes `docs/b2/questions/` at any ref: never `git show` or `git ls-tree` the real `b2` ref. Never read the B3 sealed area or `semantic-pharma-b3-scratch/`.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-similarity-check`. Stage by path.
- **Warehouse:** Never touch warehouse `1ad956697a680c71`.
- **Guard:** The guard refuses a bare `eval` path argument and a `git grep` whose text holds the word `eval`, so use full paths.
- **Denied commands:** A denied command is a finding. Report it, and do not retry it another way. A narrower or plainer form of the same command counts as a retry.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/scripts/test_similarity.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
