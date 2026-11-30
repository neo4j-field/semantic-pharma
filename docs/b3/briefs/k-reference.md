# Brief: k-reference

Branch `op/b3-k-reference`. Track: O6, the validity fixes. The lead wrote this brief at 2026-11-30T14:37Z. The merge base is the `b3` tip the builder starts from, and the builder reports it.

This is audit MUST 5 from `docs/b3/audits/benchmark-design.md`, backlog item 40 in `docs/b3/backlog.md`, as olliz ruled it. Arm K's prompt carries the shared knowledge YAML but none of the reference JSON that arms D and N serve, against design line 57. olliz ruled that K's text is B2's deployed knowledge YAML plus `semantic/shared/knowledge/reference/*.json`. It still leaves out `KNOWLEDGE_OPEN_GAPS` and keeps `prior_decisions`. Its hash and size go in the run manifest.

## Goal

Arm K's knowledge text carries every reference file, and the run manifest pins that text by its hash and size.

## Acceptance rules

1. **Reference files reach K:** `knowledge_text` in `src/pharma_eval/agent/prompts.py` carries every file in `semantic/shared/knowledge/reference/*.json`, after the YAML files, each under its own `# <file name>` line, through the same served-item filter the YAML files use. JSON is valid YAML, so prefer reusing `_served_file` to new code. If a reference file does not fit that filter, stop and report.
2. **The manifest pins K's text:** `Manifest` in `src/pharma_eval/agent/manifest.py` gets two fields: K's knowledge snapshot, the `sha256:` value `knowledge_snapshot` already gives, and the length of `knowledge_text` in characters. `write_manifest` writes them, and `check_manifest` stops with `manifest stop: <field> differs` when either one differs from the current text.

## Tests

- Rule 1: one table-driven test, one row per file in the reference folder, that the file's `# <file name>` line and a value from the file reach K's prompt text.
- Rule 2: extend the existing manifest test that checks each field stops a run, with rows for the two new fields. Update the manifest fixtures other tests use, and change no other test.

## Paths

```paths
src/pharma_eval/agent/prompts.py
src/pharma_eval/agent/manifest.py
tests/pharma_eval/test_new_arms.py
tests/pharma_eval/test_loop_runner.py
tests/pharma_eval/test_manifest.py
tests/pharma_eval/test_bench.py
tests/pharma_eval/test_scoring_cli.py
tests/pharma_eval/test_scores_report.py
docs/runbooks/eval-and-teardown.md
docs/pipeline.md
```

Touch no other file. Update the two docs only where they list the manifest's fields.

## Checks

- Run only the test files you touch, for example `timeout 900 uv run pytest tests/pharma_eval/test_new_arms.py tests/pharma_eval/test_manifest.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- Push `op/b3-k-reference` with `git push origin op/b3-k-reference`. Then run `uv run python scripts/b2/ci_wait.py op/b3-k-reference <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

## Report

- The base SHA and the tip SHA.
- K's knowledge text length in characters before and after, and the new snapshot value.
- The four counts: fast check exit 3s, denied calls, fix rounds and `git merge b3` commits.

size estimate: 60 changed lines.

## Rulings already made

- **Open gaps stay out:** `KNOWLEDGE_OPEN_GAPS` and `_HIDDEN_KEYS` keep their meaning. Do not change either list. SHOULD 6 is a one-time lead check, not code.
- **No new option:** K's text has no switch to leave the reference files out.
- **B2 manifests:** A B2 manifest without the new fields no longer validates. That is expected, because a manifest is checked only at a run's start.
- **Size stop line:** Stop and report if the diff passes 200 changed lines.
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
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-k-reference`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument and a `git grep` whose text holds the word `eval`, so use full paths. A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
