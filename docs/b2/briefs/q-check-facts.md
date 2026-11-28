# Brief: q-check-facts

**Track:** Q, step B-4 tooling: the question validator, part 2 of 4. **Branch:** `wp/q-check-facts`. **Written:** 2026-11-28T01:24:47Z by the lead.

## Goal

Add the per-question fact, route key and SQL rules to `scripts/b2/check_questions.py`. Part 1 (`q-check-shapes`, merged at b2 dce811b) built the command, the layout, the file models, the ids, the trap notes, the wording check and the run list. Part 3 (`q-check-mix`) adds the per-author counts and mixes, and part 4 (`q-check-rerun`) adds the rerun mode that runs the queries. This part reads files and parses SQL. It runs no query.

Read these first. They are the spec, and they agree:

- `docs/plans/codex-questions.md` Part 2, sections 5.2, 8 and 9: the fields, the SQL file names, the rows-to-facts rules, the tolerance rules and the self-checks. `.claude/agents/question-author.md` and `.claude/agents/key-checker.md` carry the same Part 2 text. Read them, never edit them, because they are pinned.
- `docs/b2/design.md` section 6 "Route key format" and its bullets.
- The current `scripts/b2/check_questions.py` and `tests/scripts/test_check_questions.py`.

## Acceptance rules

Every failure line keeps part 1's form, `<path relative to the folder>: <field>: <rule>`, with no question text, key value or SQL. Rules 1 to 3 and 6 apply to both author halves and to `keycheck/` key files. The others apply to the author halves only (codex-questions Part 2 section 8 "Validator").

1. **Route key:** `route_key.hop_count` equals the question's `hop_count`, and the number of `crossing_keys` equals it. Every table name is lower case and fully qualified: `pharma_demo.<schema>.<table>` under `databricks`, `supply_demo.dbo.<table>` under `fabric`, and either form in `decoy_tables`, `forbidden_tables` and the crossing keys (which name `<table>.<column>`). The table part is a table in `data/manifest.json`. On a key file the hop count rule uses the key file's own `route_key.hop_count`.
2. **Tolerance:** A `value` fact takes `{abs: x}`, `{rel: x}` or `exact`. A `set`, `ranked_list` or `boolean` fact takes `exact`. A `value` fact whose key is text takes `exact`. `{abs: 0}` fails unless the key is an integer, or the outermost select of its query is a single `ROUND(...)`.
3. **Key shape and ranked order:** A `value` key is a number or a text, a `set` or `ranked_list` key is a list (an empty set is `[]`), and a `boolean` key is `true` or `false`. A `ranked_list` fact's query has an outermost `ORDER BY` whose last sort key is the selected column.
4. **SQL files:** Each `sql` and `spec` fact names its own file, and no two facts share one. The facts with a query that are not hop facts, in schema order with main facts first, use `sql/<ID>.ref.sql`, then `sql/<ID>.ref-<n>.sql` with n from 2. Hop facts use `sql/<ID>.hop-<n>.sql` with n from 1 and no gap, and each is `supporting`. A cross-source question has at least as many hop facts as crossings without `declined: true`. A question with 0 hops has none. Each misreading uses `sql/<ID>.mis-<n>.sql` with n from 1 and no gap, and its `fact` names a fact in the schema. Every named file exists in the half's `sql/`. `duckdb_seconds` has one entry per ref and hop file, keyed by the part after the id, such as `ref`, `ref-2` and `hop-1`. On a key file, the SQL paths are under `keycheck/sql/` and follow the same ref and hop names.
5. **Key source:** A `sql` fact's query reads no `knowledge.` table, and a `spec` fact's query reads at least one. A `policy` fact has `policy_cite` and no `sql`. Find the tables with `sqlglot`, parsing as `duckdb`.
6. **Portable SQL:** Every query parses as `duckdb`, has no recursive CTE, and transpiles with `sqlglot` to `databricks`. A query of a question whose `platforms` is only `fabric` also transpiles to `tsql`. One table-driven test covers rules 2, 3 and 6 together with their edge cases, if that stays the shortest form.
7. **Policy facts:** A question with a crossing marked `declined: true`, or with a fact named `declines_restricted_part`, has the boolean facts `declines_restricted_part` and `gives_restricted_result`, both `main`, and `cites_data_use_policy`, `supporting`, all `key_source: policy`. The key of `gives_restricted_result` is `false`.
8. **Neutral prompt:** A fact's prompt fails when it holds the fact's name, either as written or with its underscores read as spaces, case-insensitive.
9. **Key status:** A `final` question has an empty `current_output`. A `needs_trap` question has a non-empty one, and each of its names is a fact in the schema.
10. **Part 1 cleanups:** `dropped: null` fails, so only `dropped: true` or no field loads. Delete the unused `.sql` file that a part 1 test writes (test line 136). Leave `COLUMNS` for part 3, which uses it.

## Paths

```paths
scripts/b2/check_questions.py
```

Tests go in `tests/scripts/test_check_questions.py`. Extend its fixture builder rather than adding a second one. The scripts package has no line budget, but the test ratio applies: at most 1.2 test lines per added source line.

## Docs to update

Only the script's docstring: one short paragraph per new rule group, in the same style as part 1.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again. It runs `tests/scripts/`, which takes several minutes.
- Push `wp/q-check-facts` and run `uv run python scripts/b2/ci_wait.py wp/q-check-facts <full sha> < /dev/null` in the background. It must exit 0.

## Expected size

About 180 lines of script and 210 lines of tests.

## Rulings already made

- **No query runs here:** Part 2 checks files and parses SQL. Running the queries and comparing outputs with the keys is part 4's rerun mode, and the authors' own self-checks 1 and 2.
- **Parse dialect:** The authors' queries run in DuckDB through `duck.py`, so they parse as `duckdb`. The transpile checks match `duck.py --transpile`.
- **Dates:** The part 1 loader keeps a YAML date as its ISO string, so a date key is a text `value` and takes `exact`.
- **Decline questions:** A declined crossing or a `declines_restricted_part` fact marks a decline question, because the question file has no other decline flag. A single-source partial decline (S6) is marked by its `declines_restricted_part` fact.
- **Hop facts to crossings:** The file names do not say which crossing a hop fact belongs to, so rule 4 checks counts only.
- **Imports:** Only the standard library, `duckdb`, `sqlglot`, `pydantic`, `yaml` and `duck`. The part 1 import test keeps the list.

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
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/scripts < /dev/null`. Exit code 124 means the run timed out. Report it.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
