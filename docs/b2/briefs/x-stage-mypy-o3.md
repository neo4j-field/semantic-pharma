# Brief: x-stage-mypy-o3

**Track:** X, the Stage mypy fix after the stage O3 checkpoint. **Branch:** `wp/x-stage-mypy-o3`. **Written:** 2026-11-28T10:19:53Z by the lead.

## Goal

Full mypy is red on b2 594043e, in the Stage mypy job of CI run 46134282969. It found 17 errors in 8 files. Fix every error so that `uv run mypy` exits 0. Change no behavior.

These are the errors, copied from the job log:

```
tests/scripts/test_leak_scan.py:33: error: Dict entry 2 has incompatible type "str": "object"; expected "str": "str"  [dict-item]
tests/pharma_semantic_neo4j/test_config.py:43: error: "Neo4jSettings" gets multiple values for keyword argument "instance"  [misc]
tests/pharma_semantic_neo4j/test_config.py:43: error: Argument 1 to "Neo4jSettings" has incompatible type "*dict_values[str, str]"; expected "Neo4jInstance | None"  [arg-type]
tests/pharma_semantic_neo4j/test_config.py:45: error: "Neo4jSettings" gets multiple values for keyword argument "instance"  [misc]
tests/pharma_semantic_neo4j/test_config.py:45: error: Argument 1 to "Neo4jSettings" has incompatible type "*dict_values[str, str]"; expected "Neo4jInstance | None"  [arg-type]
src/pharma_eval/scoring/auditor.py:360: error: Incompatible types in assignment (expression has type "ResourceNames", variable has type "tuple[Any | None, Any | None]")  [assignment]
src/pharma_eval/scoring/auditor.py:363: error: "tuple[Any | None, Any | None]" has no attribute "physical"  [attr-defined]
src/pharma_eval/scoring/route.py:124: error: No overload variant of "map" matches argument types "Callable[[object, object], bool]", "list[Any]", "object"  [call-overload]
tests/pharma_eval/test_extract.py:150: error: Argument 1 to "Extraction" has incompatible type "dict[str, object]"; expected "Mapping[str, bool | int | float | str | date | list[str | int | float | date] | None]"  [arg-type]
tests/pharma_eval/_harness_fakes.py:105: error: Dict entry 0 has incompatible type "str": "int"; expected "str": "Sequence[str]"  [dict-item]
tests/pharma_eval/_harness_fakes.py:105: error: Dict entry 1 has incompatible type "str": "int"; expected "str": "Sequence[str]"  [dict-item]
tests/pharma_eval/_harness_fakes.py:105: error: Dict entry 2 has incompatible type "str": "int"; expected "str": "Sequence[str]"  [dict-item]
tests/pharma_eval/_harness_fakes.py:110: error: Dict entry 0 has incompatible type "str": "list[str]"; expected "str": "str"  [dict-item]
tests/pharma_eval/_harness_fakes.py:110: error: Dict entry 1 has incompatible type "str": "list[Never]"; expected "str": "str"  [dict-item]
tests/pharma_eval/test_bench.py:52: error: Module "pharma_eval.agent.cli" does not explicitly export attribute "load_harness_config"  [attr-defined]
tests/pharma_eval/test_bench.py:86: error: Unused "type: ignore" comment  [unused-ignore]
tests/pharma_eval/test_scoring_cli.py:115: error: Invalid index type "object" for "dict[str, dict[str, Any]]"; expected type "str"  [index]
```

**Split, 2026-11-28T10:29:03Z:** The fast check's test ratio refused the whole fix: 14 test lines against 5 source lines. So this branch now keeps only the three `src/` files in its paths. `wp/x-stage-mypy-o3-tests` makes the test file fixes, as its own brief says. Rule 1 holds only when both have merged. On this branch, full mypy reports only the test file errors and `test_bench.py:52`.

## Acceptance rules

1. **mypy is clean:** `timeout 900 uv run mypy < /dev/null` exits 0. Put its last line in your report.
2. **No behavior change:** Fix each error with a type: an annotation, a typed literal, a `cast` only where the value is already checked, or the right import. Do not add a `# type: ignore`. Do not change what any function returns or raises. The two `src/` errors in `auditor.py` and `route.py` must keep the same results, and the existing tests prove that.
3. **Imports:** For `test_bench.py:52`, import `load_harness_config` from the module that defines it. Change `src/pharma_eval/agent/cli.py` only if no such import works. Remove the unused `type: ignore` at `:86`.
4. **No new tests:** This branch adds no test. The existing tests are the check. Rule 2 says why.

## Paths

```paths
src/pharma_eval/scoring/auditor.py
src/pharma_eval/scoring/route.py
src/pharma_eval/agent/cli.py
```

**Line budget:** The eval package is over its budget. This branch must not raise the eval source count or the eval test count. Type fixes should be about line neutral. If one cannot be, stop and report before you push.

## Docs to update

None.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Then `timeout 900 uv run mypy < /dev/null`. It must exit 0. Its last line goes in your report.
- `timeout 900 uv run pytest <each test file you change> < /dev/null`, plus `tests/pharma_eval/test_auditor.py` and `tests/pharma_eval/test_route.py` if they exist, for the two `src/` files.
- Push `wp/x-stage-mypy-o3` and run `uv run python scripts/b2/ci_wait.py wp/x-stage-mypy-o3 <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 40 changed lines

## Rulings already made

- **Ownership:** `wp/l-knowledge-parity` owns `tests/pharma_semantic_neo4j/`. It is parked, and its diff does not touch `test_config.py`, so this branch may change that one file.
- **Other errors:** Fix only the 17 errors above. If mypy finds any other error, report it. Do not fix it.
- **Merge of b2:** Do not merge `b2` unless the lead asks.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope, so it goes to `docs/b2/blocked.md`, not into the plan. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test. This branch adds none, by rule 4.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run mypy < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
