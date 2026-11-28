# Brief: x-openssl-check

**Track:** X, the follow-up to BLK-20. **Branch:** `wp/x-openssl-check`. **Written:** 2026-11-28T18:54:19Z by the lead.

## Goal

The bundled `msodbcsql18` Fabric driver opens `/opt/homebrew/opt/openssl/lib/libssl.dylib` and needs OpenSSL 3. A Homebrew openssl@4 install repointed that link, and the C-3 reload failed after the Databricks load had already run. daz repointed the links to openssl@3, but a `brew upgrade` or reinstall of openssl@4 breaks them again. The operator asked, with the user's approval, for a quick check that refuses before any connection of a live Fabric step when that library is not OpenSSL 3.

## Acceptance rules

1. **The check:** A new function `require_openssl3()` in `src/pharma_infra/core/openssl.py` does nothing on a platform other than macOS (`sys.platform != "darwin"`). On macOS it loads `/opt/homebrew/opt/openssl/lib/libssl.dylib` with `ctypes` and reads `OpenSSL_version_num()`, with its return type set to `ctypes.c_ulong`. The major version is the top 4 bits, `num >> 28`.
2. **Refusal:** When the major version is not 3, or the library cannot be loaded, it raises an error before any connection. The message names the found version, or the load failure, and the fix: repoint `libssl.dylib` and `libcrypto.dylib` in the Homebrew openssl lib folder to openssl@3. It also points to `docs/aura-certificate.md`, section "B2 follow-up", in the main checkout. Pick the error type from what the scripts already raise.
3. **Wired in before any connection:** `scripts/live/reload_warehouses.py` and `scripts/live/deploy_layers.py` call `require_openssl3()` in `main()`, right after `guard.require_ready()` and before any connection or load. The reload's Databricks step then never runs when the Fabric driver would fail.

**Test:** Use one table-driven test in `tests/pharma_infra/test_openssl_check.py` for rules 1 and 2, with the platform and the loader monkeypatched, so it loads no real library. Its cases are:
- not macOS: passes and loads nothing;
- version 3: passes;
- version 4: refuses, and the message names the fix and the doc;
- the load raises `OSError`: refuses.

Rule 3 needs no test, because the live scripts get no tests here.

## Paths

```paths
src/pharma_infra/core/openssl.py
tests/pharma_infra/
scripts/live/reload_warehouses.py
scripts/live/deploy_layers.py
```

**Paths widened, at 18:59:58Z:** The infra tests budget is over and works as a ratchet. So the builder trims redundant tests elsewhere in `tests/pharma_infra/` to make room for the new table test. It removes only tests that another test already covers, and it changes no assertion that still runs.

**Line budget:** Keep the new module to the fewest lines that meet the rules. The pinned 1.2 test ratio applies. If the fast check fails a budget or the ratio, stop before you push and report the counts. The lead then cuts or splits the branch. Do not touch `scripts/live/guard.py`, which is pinned.

## Docs to update

None. The doc the message points to is in the main checkout, which the operator keeps.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/pharma_infra/test_openssl_check.py < /dev/null`.
- Push `wp/x-openssl-check` and run `uv run python scripts/b2/ci_wait.py wp/x-openssl-check <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.
- Do not run the live scripts. Make no live call. Docker is not needed.

size estimate: 60 changed lines

## Rulings already made

- **Approval, at 18:54:19Z:** The operator asked for this check with the user's approval. It runs alongside `wp/x-aura-certifi`. No brew pin.
- **Entry points:** The eval arms are W, D and N. They reach the Fabric tables only through the Databricks federated catalog and never load `mssql_python`, so no arm F run entry point exists to wire. The two live scripts are the live Fabric steps. Do not wire the check into `src/pharma_load/` or `src/pharma_infra/core/sql.py`.
- **Live script bodies:** The operator approved the two `main()` changes. The lead records the new script hashes at the merge.
- **The reload:** The reload rerun does not wait for this branch.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_infra/test_openssl_check.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
