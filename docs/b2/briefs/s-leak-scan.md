# Brief: s-leak-scan

**Track:** S, scope ruling R12 (go rule G5). **Branch:** `wp/s-leak-scan`. **Written:** 2026-11-28T08:06:37Z by the lead.

## Goal

Add one short script, `scripts/b2/leak_scan.py`, with one fixture test. It scans the layer side of the tree for text from the scored questions and keys. In B2, go rule G5 means this scan. The lead runs it at the tag, against the sealed folder, so the script must print ids and paths only.

Read these first. They are the spec:

- `docs/b2/inputs/scope-1128/scope-1128.md`, sections R12 and R14.
- `src/pharma_eval/scoring/holdout_audit.py`, for `_shingles` (line 178), `_holds` (line 210), `_leaves` and `SHINGLE_WORDS`. It stays as it is (R14).
- `src/pharma_eval/scoring/scoring_files.py` `schemas` and `src/pharma_eval/scoring/compare.py`, for the `--schemas` layout and the question file model.

## Acceptance rules

1. **Command:** `uv run python scripts/b2/leak_scan.py --schemas <folder> < /dev/null`. `<folder>` holds one `<qid>.yaml` question file per question, in the `--schemas` layout the scorer reads. The script loads them through the existing question file model.
2. **Scored and public:** A question with `set: eval` is scored. Its terms are its question text, its `reading:` line and each text `key` value. The public side is every `set: dev` question in the folder, plus `docs/b2/business-spec.md`, `docs/b2/data-dictionary.md` and `docs/b2/author-examples.md`. A term that also appears on the public side is not a leak.
3. **Terms:** The terms are the exact texts, the multi-word key texts and the 6-word shingles of each text. A single value, such as one number, one code or one word, is not a term. Reuse `_shingles` and `_holds` from `holdout_audit.py` by import. Do not copy them.
4. **What is scanned:** The scan covers every tracked file under `semantic/`, which holds the knowledge inputs, both layers' compiled outputs, the certified SQL and the parity list. It also covers `src/pharma_eval/agent/prompts.py`, `src/pharma_semantic/shared/tool_contract.py` and `contracts/tools.md`, the agent prompts and the tool definitions. Read the file list from `git ls-files`. Hold the paths in one constant.
5. **Output:** It prints one line per hit, `<qid> <path>`, sorted, and nothing else. It never prints a term, a key or question text. It exits 0 with no hit, 1 with any hit and 2 when it cannot run, such as a missing or unreadable folder. The exit 2 message names the path only.
6. **One test:** One table-driven test in `tests/scripts/test_leak_scan.py`, on a fixture tree in `tmp_path`. Rows: an exact question text hit, a 6-word shingle hit, a multi-word key hit, a single-value key that is not a hit, a term that is also on the public side so is not a hit, and a missing folder that exits 2. Point the script's scan root and public paths at the fixture with `monkeypatch`.

## Paths

```paths
scripts/b2/leak_scan.py
```

Tests go in `tests/scripts/test_leak_scan.py`. The scripts package has no line budget, but the test ratio applies: at most 1.2 test lines per added source line.

## Docs to update

Only the script's docstring: what it scans, the usage line and the exit codes.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 600 uv run pytest tests/scripts/test_leak_scan.py < /dev/null`.
- Push `wp/s-leak-scan` and run `uv run python scripts/b2/ci_wait.py wp/s-leak-scan <full sha> < /dev/null` in the background. It must exit 0.

size estimate: 150 changed lines

## Rulings already made

- **No sealed reads:** You never read the sealed area, `runs-local/` or any real question file. The test uses a fixture only. You do not run the script on real data. The lead runs it at the tag.
- **Not wired:** The scan is not wired to layer merges, CI or the fast check. It is one script the lead runs.
- **Old audit stays:** `holdout_audit.py` stays and is not edited (R14). It is not the G5 gate in B2.
- **"Check texts":** R12 names "question, check and key texts". Here they are the question text, the `reading:` line and the text keys of each scored question file.
- **Allow rule:** The lead's allow list has no rule for this script yet. The lead asks the operator for one in `docs/b2/blocked.md` (BLK-9). That does not block this branch.
- **Imports:** Only the standard library, `pyyaml`, `pydantic` and the `pharma_eval` modules named above. No new dependency.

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
- Add no option, flag, setting, abstraction or process that the plan does not name. `--schemas` is the one option.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 600 uv run pytest tests/scripts/test_leak_scan.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test file you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
