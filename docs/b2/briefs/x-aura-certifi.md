# Brief: x-aura-certifi

**Track:** X, the C-3 Aura reset fix for BLK-18. **Branch:** `wp/x-aura-certifi`. **Written:** 2026-11-28T18:49:23Z by the lead.

## Goal

`neo4j.io` now serves an SSL.com certificate chain. Its root, SSL.com TLS RSA Root CA 2022, is missing from the macOS bundle `/private/etc/ssl/cert.pem` that the uv Python trusts. So every arm N connection fails in `connect()` in `src/pharma_semantic/neo4j/graph.py`, with `CERTIFICATE_VERIFY_FAILED: self-signed certificate in certificate chain`. certifi has the root. The user approved certifi as a declared dependency, as option (a) on BLK-18. This branch declares it and makes `connect()` trust the certifi bundle, with certificate checks kept on.

## Acceptance rules

1. **certifi is declared:** `pyproject.toml` lists `certifi` in `[project] dependencies`. `uv.lock` keeps certifi at 2026.11.20, so no locked version of any package changes. Only the project's own dependency list in `uv.lock` gains certifi.
2. **connect() trusts certifi on a TLS URI:** For a `neo4j+s://` URI, the driver that `connect()` builds verifies the server against `certifi.where()`, with certificate and hostname checks on. For a plain `bolt://` or `neo4j://` URI, such as local Docker, the driver config stays as it is now. `Neo4jSettings.uri` itself is not changed.
3. **Checks stay on:** No code path uses `neo4j+ssc`, `TrustAll`, `CERT_NONE` or `check_hostname = False`.

**Driver fact to check first:** The neo4j Python driver refuses the `encrypted`, `trust`, `trusted_certificates` and `ssl_context` settings with a `+s` or `+ssc` URI scheme. Read the installed driver's source or docs and choose the least code that meets rule 2. Two candidates:
- connect with the plain scheme and `encrypted=True` plus `trusted_certificates=TrustCustomCAs(certifi.where())`;
- or connect with `ssl_context=ssl.create_default_context(cafile=certifi.where())`.

Do not set `SSL_CERT_FILE` or any other process environment variable from code.

**Tests:** Use one table-driven test in `tests/pharma_semantic_neo4j/test_graph.py` for rules 2 and 3. Its cases are a `neo4j+s://` URI and a `bolt://` URI. It checks the scheme and the trust settings passed to `GraphDatabase.driver`, on a monkeypatched driver, so it makes no network call. Keep it short, because of the ratio below.

## Paths

```paths
pyproject.toml
uv.lock
src/pharma_semantic/neo4j/graph.py
src/pharma_semantic/neo4j/config.py
tests/pharma_semantic_neo4j/test_graph.py
```

**Line budget:** The semantic package is over its budget, so the branch adds no net semantic source line. Pay for new lines by removing code that nothing calls, or that repeats other code, in `graph.py` or `config.py`. `tool_context.py` and `tools.py` belong to the open branch `wp/l-gaps-both-n`. The pinned 1.2 test ratio applies. If the fast check fails a budget or the ratio, stop before you push and report the counts. The lead then splits the branch.

**uv.lock:** Update it with `uv lock --offline < /dev/null`. If that command is denied or fails, stop and report it. Do not try another form.

## Docs to update

None. Do not edit `CLAUDE.md` or any file under `.claude/`.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/pharma_semantic_neo4j/test_graph.py < /dev/null`.
- Push `wp/x-aura-certifi` and run `uv run python scripts/b2/ci_wait.py wp/x-aura-certifi <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.
- Make no live call. Docker is not needed.

**Report:** Include the certifi version that `uv.lock` holds and the diff of `uv.lock`.

size estimate: 40 changed lines

## Rulings already made

- **Approval, at 18:49:23Z:** The operator relayed the user's approval of option (a) on BLK-18: certifi as a declared dependency, with no version change.
- **B1's rules hold:** The B1 investigation fixed the same error with `SSL_CERT_FILE` set to the venv certifi bundle. Never use `neo4j+ssc`, and never turn off certificate checks.
- **TLS failure in a scored run:** A TLS failure in a scored run is a stop. That rule is the lead's, so add no code for it.
- **Version record:** The lead records the certifi version and the bundle sha256 in the audit log at the merge. B2's run manifest has no backend line, so the branch adds no manifest code.
- **Scope:** Change only `connect()` in `graph.py`. Other driver call sites, such as `src/pharma_infra/neo4j/`, stay as they are.
- **Fabric:** BLK-20, the OpenSSL problem, is separate and out of scope here.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_semantic_neo4j/test_graph.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
