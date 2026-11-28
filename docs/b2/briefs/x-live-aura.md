# Brief: x-live-aura

**Track:** X, the live script bodies step C-3 needs, part 2. **Branch:** `wp/x-live-aura`. **Written:** 2026-11-28T16:23:54Z by the lead.

## Goal

Write the body of the approved live script `scripts/live/reset_aura.py`, the action "Reset Aura". Today it is a stub that refuses to run. It wipes the scored Neo4j instance, loads the knowledge layer and writes the snapshot. The lead runs it from its own worktree at step C-3 and again at C-7. The body reuses `run_reset` in `src/pharma_semantic/neo4j/cli.py`, with its identity gate, and copies none of its logic, the same way `scripts/live/regenerate_data.py` calls the generator. Aura is never paused.

This came out of `x-live-ops`, because no setting holds the expected Aura id. Read `docs/b2/briefs/x-live-ops.md` and the tests on `wp/x-live-ops` if they help, but this branch owns only the paths below.

## Acceptance rules

1. **Guard first:** The script calls `guard.require_ready()` before it reads the id file, loads a setting or opens a connection. When the guard refuses, no connection opens and nothing is written.
2. **Recorded id:** The expected id is the only line of the fixed file `aura-b2.id` in the B2 scratch folder, `guard.B1_DONE.parent / "aura-b2.id"`, with surrounding white space stripped. When the file is missing or empty, the script exits nonzero before it opens a connection.
3. **Fixed call:** The script takes no argument, option or flag. It builds the load plan from `data/manifest.json`, `data/` and the knowledge folder under `guard.ROOT`, as absolute paths, and calls `run_reset` on the scored instance only, never the dev selector.
4. **Aura gate:** Nothing is written unless `db.info()` returns the recorded id, which `run_reset` already checks. The script never calls a pause.
5. **One line per step:** The script prints one line per step and a last line with the snapshot hash and path.
6. **Id stays secret, 16:27:03Z:** No printed line, log line or error message holds the recorded id or the id `db.info()` returns, on a pass or a refusal. Today `run_reset` prints the database id in `src/pharma_semantic/neo4j/cli.py`, and `check_identity` puts both ids in its `ResetRefusedError` message in `src/pharma_semantic/neo4j/reset.py`. **Ruling, 16:32:00Z:** The script handles this, and no `src/` line changes. Any `src/` line would start the pinned test ratio, and 3 source lines allow only 3 test lines. While `run_reset` runs, the script sends stdout through a small writer that replaces the recorded id with `<recorded id>` and passes each line on at once. On `ResetRefusedError` the script prints a fixed line saying the gate refused the id, never `str(err)`, and exits nonzero with nothing wiped. The script's own tests check both cases with the made-up id.

## Paths

```paths
scripts/live/reset_aura.py
```

The two `src/` files joined at 16:27:03Z and left at 16:32:00Z, when rule 6 moved into the script. Revert every `src/` change and every change to `tests/pharma_semantic_neo4j/test_reset.py`.

Matching tests go in one new file, `tests/scripts/test_live_aura.py`. Do not use the `test_b2_` prefix, because the launch script refuses an unpinned `test_b2_` file.

## Docs to update

Only the script's own docstring. Keep the stub's first line.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 600 uv run pytest tests/scripts/test_live_aura.py < /dev/null`.
- Push `wp/x-live-aura` and run `uv run python scripts/b2/ci_wait.py wp/x-live-aura <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.
- Do not run a live script yourself. The guard hook allows them only from the lead's worktree, and the lead runs them after the merge.
- Never read or create `aura-b2.id` yourself. Tests use a temporary folder in place of the scratch folder.

size estimate: 220 changed lines

## Tests

One table-driven test covers rules 1 and 2: the guard refuses, the file is missing, and the file is empty, and in each case no connection opens. One test covers rules 3 to 5 with a fake `connect_fn` and a fake graph: the plan paths are absolute under the root, the gate passes on the recorded id and fails on another id with no write, and the printed lines end with the hash and path. Patch the guard, the settings and the connection. No test makes a live call, recorded or not.

## Rulings already made

- **Id file, 16:23:54Z:** No setting holds the expected id, and the runbook `docs/runbooks/neo4j-aura.md` records it only by operator steps that read `.env`. So the operator records the bare `db.info()` id of the scored instance in `aura-b2.id`, and the script reads that one file. This is a fixed path, not a new setting. Add no setting, environment variable or flag for it.
- **Operator answer, 16:26Z:** The operator wrote `aura-b2.id`, mode 600, one line holding the 64-hex `db.info()` id of scored Aura instance 1. The id is secret: never print it, log it or put it in an error. Tests use a made-up id.
- **Bodies are not pinned:** When the lead merges this branch, it records the body's sha256 in the audit log. A later change to a merged body is a `blocked.md` entry. So keep the body to the calls above.
- **No new settings or dependencies:** Use only the settings and the clients `run_reset` already reads. A missing setting is a report, not a new setting.
- **Never:** No call pauses Aura, touches warehouse `1ad956697a680c71`, deletes a resource or grants to a new principal.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 600 uv run pytest tests/scripts/test_live_aura.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
