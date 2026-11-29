# Brief: s-schemas-hash

**Track:** S, pre-tag item S-7, schemas hash part. **Branch:** `wp/s-schemas-hash`. **Written:** 2026-11-29T02:51Z by the lead. It starts only after `wp/s-score-normalize` and `wp/s-section-scope` have both merged into `b2`.

## Goal

`pharma-score` scores against whatever `--schemas` folder it is given. Nothing checks that this folder is the one the runs used. The run manifest records the hash of that folder as `holdout_sha256`. `pharma-score` must refuse to score when the folder's hash differs from the recorded one. This is a scoring change only, not a layer change.

Write the failing test first, then the code.

## Acceptance rules

1. **Required manifest:** Each `pharma-score` subcommand that takes `--schemas` takes a required `--manifest <path>` option. S-7 names this check, and an optional flag could skip it.
2. **Hash check:** Before it reads any record or schema file, the subcommand loads the manifest with the existing `Manifest` model in `src/pharma_eval/agent/manifest.py` and hashes the `--schemas` folder with its `holdout_sha256`.
   - On a match, it goes on as now.
   - On a mismatch, it refuses with a `ConfigError` that names both hashes and the folder.
   - A manifest it cannot read or validate fails the same way, with a `ConfigError` that names the path.
   - Reuse the existing model and hash function. Write no new hash code and no new manifest model.
3. **Callers:** Update every existing test call and docs example of these subcommands to pass `--manifest`. `scripts/live/bench.py` passes its arguments through, so it does not change.
4. **Tests:** One table-driven test in `tests/pharma_eval/test_scoring_cli.py` covers a match, a mismatch and an unreadable manifest, with synthetic files in `tmp_path`. Its mismatch row checks that the message holds both hashes and the folder. Add no new test file.
5. **Size and scope:**
   - The pinned eval line budgets do not rise. Pay for the new lines with cuts in `src/pharma_eval/scoring/`. Each cut keeps its behavior, its checks and its message text. Name each cut in the report.
   - The fast check caps test lines added at 1.2 per source line added. A joined test line counts as an added line.
   - If `src/pharma_eval/scoring/` importing `pharma_eval.agent.manifest` breaks an import contract, stop and report before you change any contract. `pyproject.toml` is not yours.
   - `scripts/live/` does not change, and nothing under `semantic/` changes.
6. **Added, member quote casefold, daz and toq ruling stamped 03:40Z, logged 2026-11-29T03:17:22Z:** In `_quoted` in `src/pharma_eval/scoring/extract.py`, the per-member check on a list of strings folds NFKC and dashes but does not casefold, while `compare._member` does. So a member given in another case fails the quote check, is extracted once more, and then counts as not given. Add `.casefold()` on both sides of that member comparison only. The plain `quote` path stays case-sensitive, so the existing `"plant zeta shipped", False` row must still hold. Add one row to the existing `QUOTES` table in `tests/pharma_eval/test_extract.py`, where a member in another case than the answer holds. Pay for any line in the same way as rule 5.
7. **Added, full mypy fix, lead ruling 2026-11-29T03:31:15Z:** `tests/pharma_eval/test_bench.py:176` calls `monkeypatch.setattr(bench.plans, "RESERVE_USD", 2)`, and full mypy fails there, because `pharma_eval.bench` does not export `plans`. Patch the same object through `pharma_eval.agent.plan` instead, imported the way the other tests in that file import their modules, with no change to the check. `tests/pharma_eval/test_bench.py` is in the paths for that line only. `timeout 900 uv run mypy < /dev/null` must end with `Success`.
8. **Added, hashed folder, lead correction 2026-11-29T03:44:30Z:** The goal above was wrong about which folder the manifest hashes. `holdout_sha256` in the run manifest is the hash of the whole holdout folder, the manifest's `holdout_dir`. The schemas are that folder's `schemas/` subfolder, beside the two question files. So a hash of the `--schemas` folder itself never matches a real manifest. The check must hash the folder that holds `--schemas`, its parent, with the same `holdout_sha256`, and the mismatch message names that folder. Change the test's synthetic layout to match: a holdout folder with a `schemas/` subfolder and at least one other file, and the manifest outside the holdout folder. Keep the same table rows, plus one row where only the file beside `schemas/` changes and the check refuses. Update the `docs/pipeline.md` Schemas bullet and the runbook sentence to say the folder that holds `--schemas`.

## Paths

```paths
src/pharma_eval/scoring/
docs/runbooks/eval-and-teardown.md
tests/pharma_eval/test_scoring_cli.py
tests/pharma_eval/test_scores_report.py
tests/pharma_eval/test_holdout_audit.py
tests/scripts/test_live_bench.py
tests/conftest.py
tests/pharma_eval/test_extract.py
tests/pharma_eval/test_bench.py
docs/pipeline.md
```

`src/pharma_eval/scoring/` outside `cli.py` is for cuts only, except the rule 6 change in `extract.py`. `tests/pharma_eval/test_extract.py` was added at 2026-11-29T03:40Z, for rule 6's row only. `docs/pipeline.md` was added at 2026-11-29T03:39:22Z, after review round 1, for its extract, scores and report examples and its Schemas bullet only. `src/pharma_eval/agent/manifest.py` is not in the paths, because the brief needs no change there.

## Docs to update

- The `cli.py` module docstring and its usage lines.
- The `pharma-score` commands in `docs/runbooks/eval-and-teardown.md`.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null` until it ends with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run mypy < /dev/null`, after the fast check. Put its last line in the report.
- `timeout 600 uv run pytest <each test file you change> < /dev/null`.
- Push `wp/s-schemas-hash` and run `uv run python scripts/b2/ci_wait.py wp/s-schemas-hash <full 40-hex sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 120 changed lines. Stop and report at 400.

## Rulings already made

- **Scope:** This is rule 7 of the `s-score-normalize` brief and its test from rule 10. The lead moved it here at 2026-11-29T02:40Z, because a required `--manifest` changes calls in `test_scores_report.py`. daz accepted the move at 02:48Z. The rest of S-7 shipped in `s-score-normalize`.
- **Required, not optional:** The option is required, as the lead ruled at 02:35Z. Do not add a default path or a skip flag.
- **No live call:** The tests use synthetic files and fakes. Nothing calls a model or a warehouse.
- **Never:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. Never read the sealed area, `runs-local/` or `eval/results/`. Builders cannot remove untracked files, so make no probe files. Do not merge b2 until the lead asks. Builders never rebase. Do not use `git revert`, because it is not on the allow list. To restore a file, read it with `git show <ref>:<path>` and write it back with the Write tool.

- **Return 1, 2026-11-29T03:31:15Z:** The tip b9f8bf6 is 16 lines over the eval tests budget, 7274 to 7290.
  - **No budget exception:** The budgets are pinned in `docs/b2/approval.md`, so option (a) is out.
  - **No conftest move:** Option (c) is out, because it moves counted test code to an uncounted file.
  - **Test cuts, option (b):** Cut at least 16 eval test lines in this branch's own test files: `test_scoring_cli.py`, `test_scores_report.py`, `test_holdout_audit.py` and `test_extract.py`. Prefer whole-line deletions that remove no check, such as comments, section markers and docstring lines, because a joined line counts as an added test line under the 1.2 ratio. Join lines only while the ratio check still passes. Merging tests that cover different rules is not allowed. Name each cut in the report.
  - **Size:** The stop is the brief's 400 changed lines, not 1.5 times the estimate.
  - **mypy:** Rule 7 is added for the `test_bench.py:176` error.
  - **Return check:** Run `ci_wait.py wp/s-schemas-hash <full sha> --worktree <your worktree> < /dev/null` with no `--checked`, because the branch holds no b2 merge.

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
- Add no option, flag, setting, abstraction or process that the plan does not name. The `--manifest` option is named by daz's S-7 ruling.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 600 uv run pytest tests/pharma_eval/test_scoring_cli.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
