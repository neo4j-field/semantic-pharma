# Audit, theme 1: parsing

A read-only `reviewer` audit under `docs/b3/briefs/audits.md`, at `b3` tip `a29c2ebc`. It finished at about 2026-11-30T00:04Z. The lead copies the report word for word below. Findings only. olliz triages them into the next session's backlog. olliz's NIT that each finding is tagged "B3 change" or "older code" came after this audit started, so the tags start with theme 2.

---

# AUDIT parsing (theme 1), b3 tip a29c2ebc

1. **MUST**, `src/pharma_eval/agent/sql_guard.py:305-317` (`table_refs`), used by `src/pharma_eval/scoring/auditor.py:217` and `:242`.
   - **What is wrong:** `table_refs` treats every bare or dotted identifier as a table, including aliases, columns and CTE names. `Auditor._hits` then matches the last part against the IC, restricted and deprecated table sets. So a MARKET_ACCESS run with `SELECT territory, SUM(x) AS ic_goal FROM pharma_demo.core.sales GROUP BY 1` gets a false POL-IC-03 hit, which lands in scores.csv `governance_violations` (`scores.py:169`).
   - **Fix:** Walk `find_all(exp.Table)` over the sqlglot statements from `compare._statements`, as `route.py` and `forbidden_use` already do.
   - **Size:** about 15 lines.
2. **MUST**, `src/pharma_eval/scoring/context.py` (`CONTEXT_TABLES[Arm.WAREHOUSE]`, `lambda c: [c["input"]["table"]]`), read by `precision()`.
   - **What is wrong:** It parses the model's raw input, not the name the tool resolved. `TableCatalog.find` (`agent/base_tools.py:118-134`) accepts bare, two-part and backticked names. A bare `"dc"` succeeds in the tool, but `precision` then raises ConfigError ("not in 3 parts"), and the whole Table 25 fails (`report.py:348`). A backticked `` `pharma_demo`.`core`.`account` `` matches no read and quietly lowers W precision.
   - **Fix:** Read `c["envelope"]["result"]["table"]`, the resolved name.
   - **Size:** 1 line.
3. **SHOULD**, `src/pharma_eval/scoring/compare.py:36-37` (NUMBER and GROUPING regexes in `_number` and `_same`) and `src/pharma_eval/scoring/lenient.py:39-40` (FIRST_NUMBER, PARENS, `_rate_number`, DATE_FORMATS strptime, `re.sub(r"\D", ...)`).
   - **What is wrong:** The extractor uses structured output, but `_Value` is `int | float | str` with the hint "one number or text" (`extract.py:47`, `:104`). The model can return `"1,234.5"` or `"12%"`, and the scorer then pulls the number out of that text with regexes.
   - **Fix:** For numeric facts, give the item a `float` value field in the `create_model` schema, so the API and Pydantic return a number. Keep the quote check.
   - **Note:** This changes the pre-registered scoring rule, not a pinned arm.
   - **Size:** about 20 lines.
4. **SHOULD**, `src/pharma_semantic/databricks/tools.py`, column tag query and `describe_result` (about line 335).
   - **What is wrong:** The SQL builds `CONCAT(column_name, '.', tag_name)`, and `partition(".")` splits it back apart. A column name that holds a "." gets the tag attached to the wrong column.
   - **Fix:** Select `tag_name` in its own result slot (the spare `data_type` NULL) and drop the split.
   - **Note:** D is pinned. The output only changes for dotted column names.
   - **Size:** about 4 lines.
5. **SHOULD**, `src/pharma_eval/agent/sql_backends.py:91`, `:122` (`classify`).
   - **What is wrong:** A statement error counts as a timeout when `str(exc)` contains "timeout", "timed out" or "time limit". An UNRESOLVED_COLUMN error that names a column like `session_timeout` reaches the model as "query timed out after N s" instead of the real error.
   - **Fix:** Match only the warehouse's statement-timeout error class. Whether the connector exposes it as a typed attribute is a question.
   - **Note:** This is shared by W, D and N, all pinned.
   - **Size:** about 3 lines.
6. **QUESTION**, `src/pharma_eval/scoring/context.py` (`TokenUsage._from_repr`, `ast.literal_eval`, about line 58).
   - **What is wrong:** It parses a Python repr string of usage. No current writer makes one: `loop.py:116` and `runner.py:300` write `Usage.as_dict()` through `json.dumps`. Only the test's "repr log" fixture uses it (`tests/pharma_eval/test_context.py:44`).
   - **Question:** Does any scored batch's raw log hold repr usage? If not, drop the branch.
   - **Size:** about 10 lines.
7. **NIT**, `src/pharma_eval/agent/llm.py:290`.
   - **What is wrong:** Context-too-long is detected with `PROMPT_TOO_LONG in str(exc).lower()`, a match over the whole exception text.
   - **Fix:** Read the SDK's parsed `exc.body["error"]["message"]`, or `exc.message`.
   - **Size:** 2 lines.
8. **NIT**, `src/pharma_eval/scoring/auditor.py:74` (`_MASKED_VALUE`).
   - **What is wrong:** The regex guesses at mask forms (`x+`, `#+` and others). The mask returns exactly `'***MASKED***'` (`40_governance.sql:11`).
   - **Fix:** Compare to that literal.
   - **Size:** 2 lines.
9. **NIT**, `src/pharma_eval/agent/governance_check.py:49-61` (`Governance.parse`), used by `scripts/live/ready.py:121-134`.
   - **What is wrong:** Regexes over repo SQL find CREATE FUNCTION, SET MASK and SET ROW FILTER.
   - **Fix:** In `ready.py`, compare against the SDK's typed `w.tables.get(name).row_filter` and `columns[].mask`, or parse the SQL with sqlglot.
   - **Note:** The input is repo files, not return data.
   - **Size:** about 15 lines.
10. **QUESTION**, `src/pharma_eval/scoring/audit_history.py:81-95` and the status set in `audit_evidence.new_history`.
    - **What is wrong:** It reads `system.query.history` rows by position as strings and matches the status strings `{"FINISHED","SUCCEEDED","SUCCESS"}`.
    - **Fix:** `w.query_history.list(filter_by=QueryFilter(...))` returns typed `QueryInfo` with a `QueryStatus` enum. Whether it covers Genie's internal statements is unknown.
11. **NIT**, `src/pharma_eval/agent/genie.py:120`.
    - **What is wrong:** `_state_from_sdk(message: Any)` reads its fields through an untyped value.
    - **Fix:** Type it as `databricks.sdk.service.dashboards.GenieMessage`.
    - **Note:** D is pinned.
    - **Size:** 1 line.
12. **NIT or Later**, `src/pharma_eval/agent/infra.py` (the `GO_*` regexes and `_cli_token_network_error`, and the `SDK_DEBUG_INFO` strip).
    - **What is wrong:** Regexes run over Databricks CLI token error text and over `str(exc)`.
    - **Fix:** The CLI auth path exposes only text, so the real fix is SDK OAuth instead of the CLI token, which is outside this brief.

**Checked, no finding:**
- `extract.py` uses `model_validate_json` and `transform_schema`.
- `route.py` uses sqlglot and a TypeAdapter.
- `ready.py` uses the typed grants and `Privilege`.
- `genie_check.py` and `genie_export.py` use a Pydantic model and parse the JSON once.
- `snapshot.py`, `neo4j/tools.py:224` (graph-stored JSON) and `scripts/live/guard.py` git stdout are fine.

**Later:**
- `precision()` reads only `uc_describe` for D and ignores `uc_get_context`.
- A not-found `uc_describe` object still counts as a context table.
- `sqlglot` is a runtime import but only a dev dependency in `pyproject.toml`.
- `genie_history` may count Genie's internal statements as route reads (theme 4).

**Not checked:** the regex sites in `metric_views.py`, `validate.py`, `deploy_scope.py`, `deploy.py`, `functions.py` and `compile.py`; `neo4j/tool_context.py` and `cypher.py`; `holdout_audit.py`; `report.py doc_table`; `scripts/live` beyond `ready.py` and `guard.py` (including `federation_check.py:232`). No test was run.

Worktree: `/Users/ryanknight/projects/neo4j-field/semantic-pharma-b3-wp/agent-a317d12d0f60bdb6b`
