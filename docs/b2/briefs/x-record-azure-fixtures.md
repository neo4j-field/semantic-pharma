# Brief: x-record-azure-fixtures

**Track:** X Cleanup, proposal section 6 "One-off scripts". **Branch:** `wp/x-record-azure-fixtures`. **Written:** 2026-11-27T22:03:08Z by the lead.

## Goal

Delete the one-off Azure fixture recorder and its test. It was used for one recording step and nothing imports it. The fixtures it recorded stay, because other tests read them.

## Acceptance rules

1. `scripts/record_azure_fixtures.py` and `tests/scripts/test_record_azure_fixtures.py` are gone.
2. The `mypy-scripts` hook in `.pre-commit-config.yaml` no longer names the recorder, in its `entry` or its `files` pattern. It still checks `check_ruff_baseline.py` and `check_mypy_overrides.py` as before.
3. No file in the repo still names `record_azure_fixtures` outside `docs/`. Check with `grep -rn record_azure_fixtures --exclude-dir=.git --exclude-dir=.venv .` and leave every hit under `docs/` alone, because those are history.
4. No recorded fixture file is deleted or changed.

## Paths

```paths
scripts/record_azure_fixtures.py
tests/scripts/test_record_azure_fixtures.py
.pre-commit-config.yaml
```

## Docs to update

None. The docs that mention the recorder are review notes and history.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 300 uv run pre-commit run mypy-scripts --all-files < /dev/null` if pre-commit is available through `uv run`. If the allow list denies it, say so in the report and do not try another way.
- Push `wp/x-record-azure-fixtures` and run `uv run python scripts/b2/ci_wait.py wp/x-record-azure-fixtures <full sha> < /dev/null` in the background. It must exit 0.

## Expected size

About 1,530 deleted lines and 2 changed lines. A pure deletion, so no new tests.

## Rulings already made

- The proposal's section 6 lists this script for deletion with its tests.
- Recorded fixtures stay. Only the recorder and its own test go.
- **2026-11-28T00:30:50Z, scope cut (BLK-2):** No session can edit `.pre-commit-config.yaml`, because the Edit is denied. So rule 2 moves to the operator in `docs/b2/blocked.md` BLK-2. Rule 3 holds for every file except `.pre-commit-config.yaml`. The branch is reviewed without the config change.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope, so it goes to `docs/b2/blocked.md`, not into the plan. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least change that meets the acceptance rules above.
- Each acceptance rule gets one test where new code is involved. A pure deletion adds none.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
