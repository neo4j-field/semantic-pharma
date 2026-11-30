# Audit, theme 2: types

A read-only `reviewer` audit under `docs/b3/briefs/audits.md`, at `b3` tip `1ce489bc`. It finished at about 2026-11-30T00:12Z. The lead copies the report word for word below. Findings only. olliz triages them into the next session's backlog.

---

No finding here is a MUST. None of them is shown to put a pre-registered tested result at risk. Arms T and K have the most exposure, but only through descriptive columns, and the report drops them for now.

**Types audit, theme 2. Tip 1ce489bc, B3 diff from e6518569, then older code.**

1. **SHOULD, older code made live by B3.**
   - **Where:** `src/pharma_eval/scoring/route.py:189-197` and `src/pharma_eval/scoring/scoring_files.py:123`.
   - **What is wrong:** Both pick the arm with `arm is Arm.DATABRICKS`, though `records.py:35` defines `DATABRICKS_LAYER_ARMS`. So a T run falls into the N branch. Its `layer_calls` counts only certified-query matches, and its `genie_ask` and `uc_` calls are dropped. Its `first_data_turn` ignores them too. `genie_history` also skips T. So a T run with Genie calls but no Genie SQL gets route "unknown", while a D run gets its query history filled in. K falls into the N branch as well.
   - **Fix:** Pick the arm with `arm in DATABRICKS_LAYER_ARMS` at both places, and send K to the W branch.
   - **Size:** about 3 lines.

2. **SHOULD, older code.**
   - **Where:** `src/pharma_eval/scoring/auditor.py:139-141`, used by `route.py:165-166`, and `src/pharma_eval/scoring/audit_evidence.py:50`.
   - **What is wrong:** `metadata_tools` is a set of string literals that leaves out `uc_get_context`. So in a T run, the information_schema SELECT from `uc_get_context` counts as a data statement. When it comes first, it alone decides `first_sql_ok`. Separately, `audit_evidence` reads only the `table` and `object` keys, so the `objects` that `uc_get_context` describes get no audit notes.
   - **Fix:** Add `uc_get_context` to `metadata_tools`, importing the tool-name constants instead of retyping them, and read `objects` in `audit_evidence`.
   - **Size:** about 4 lines.

3. **SHOULD, B3 change.**
   - **Where:** `src/pharma_eval/scoring/context.py:34-41` and `149-156`, called from `report.py:348`.
   - **What is wrong:** `CONTEXT_TABLES` indexes the raw input dict. `describe_table` accepts a short name such as `{"table": "core.account"}`, because `TableCatalog.find` takes short names (`base_tools.py:118-134`). The call succeeds, then `precision` raises `ConfigError`, and `pharma-score report` stops for the whole batch. T and K have no entry, so the lookup raises `KeyError` once the report covers them.
   - **Fix:** Read the resolved table name from the envelope result through a small Pydantic model, and give T an entry when the report adds T.
   - **Size:** about 10 lines.

4. **SHOULD, older code plus B3.**
   - **Where:** `runner.py` `_write` and the loop events (both `dict[str, Any]`, written with `json.dumps(default=str)`), `auditor.py:316-317`, `context.py:114-122` and `context.py:150-151`.
   - **What is wrong:** No model checks the transcript or the raw log on either side. `load_transcript` returns `cast("dict[str, Any]", json.loads(...))`. Readers index keys by hand: `event["result_chars"]`, `c["envelope"]`, `.get("catalog_settings")`. Peak context feeds the tested rows B4 and B7. Today a missing key fails loudly. A renamed key read through `.get` gives None without any error.
   - **Fix:** Define one Pydantic model each for a log event and a transcript call, used by the writer and every reader.
   - **Size:** about 60 lines.

5. **SHOULD, older code.**
   - **Where:** `src/pharma_eval/scoring/scores.py:91-97`, `cli.py:150` and `scores.py:196`.
   - **What is wrong:** `read_jsonl` returns `{}` when the file is missing, an empty value that looks like "not found". If `audit.jsonl` was never written, every run gets an empty audit. `governance_violations`, `blocked` and the two gov04 columns come out blank, and `report.py:630-631` reads blank as 0. The safety table then shows zero hits and nothing warns.
   - **Fix:** In `cmd_scores`, raise `ConfigError` when `audit.jsonl` is missing. Keep `read_jsonl`'s empty return for the resume read at `cli.py:77`.
   - **Size:** about 2 lines.

6. **SHOULD, older code.**
   - **Where:** `src/pharma_eval/scoring/scores.py:144`, `166` and `179`.
   - **What is wrong:** Columns are filled by matching names from `vars(run)` and `vars(record)`, read with `row.get(column)`. If a `RunScore` field is renamed, for example `policy_break` (which feeds the tested rows C1 and C2), its column is written as "". Then `report.py:618` reads `is_true("")` as False, a policy break rate of 0, with no error.
   - **Fix:** Set the columns that may be absent to None up front, then read `row[column]` so a missing name raises.
   - **Size:** about 4 lines.

7. **SHOULD, older code.**
   - **Where:** `src/pharma_eval/scoring/scores.py:100-104` and `177`.
   - **What is wrong:** `read_extracts` builds `Extraction` positionally from raw JSON, with `r["values"]` and `Usage(**r["usage"])`. `Violation(**v)` is built the same way. The values feed `score_run`, which gives the strict score of family A. A missing key fails loudly, but nothing checks value types.
   - **Fix:** Define a frozen Pydantic model for an `extract.jsonl` row and validate each line with it.
   - **Size:** about 15 lines.

8. **SHOULD, B3 change.**
   - **Where:** `src/pharma_eval/agent/config.py:192-201`.
   - **What is wrong:** `Prices(**prices, long_context=Prices(**long))` splats untyped YAML into a dataclass. A quoted price such as `"3.00"` is stored as a str and only fails later, inside `cost_usd`. The older code does the same: `LLMSettings(**data.get("llm", {}))`.
   - **Fix:** Validate with `TypeAdapter(Prices).validate_python(...)`.
   - **Size:** about 3 lines.

9. **SHOULD, older code.**
   - **Where:** `src/pharma_eval/records.py:96-97` and `159`.
   - **What is wrong:** `RunRecord` is a mutable dataclass. `from_dict` splats each `runs.jsonl` line into it with no runtime check of types.
   - **Fix:** Make it frozen and validate with `TypeAdapter(RunRecord)`.
   - **Size:** about 5 lines, plus any caller that sets a field, which I did not count.

10. **NIT, B3 change.**
    - **Where:** `src/pharma_eval/scoring/cli.py:86-94`.
    - **What is wrong:** `replace(r, cost_usd=<extraction cost>)` reuses a copy of the run record to carry extraction cost into `cap_stop`. A reader of `cap_stop` would take it for run cost.
    - **Fix:** Pass `cap_stop` the extraction costs as plain floats.
    - **Size:** about 5 lines.

11. **NIT, B3 change.**
    - **Where:** `src/pharma_eval/scoring/scoring_files.py:126-127`.
    - **What is wrong:** `ExecutedStatement(DB, *s, ...)` unpacks a positional 6-tuple. The field order matches today. If the fields are reordered, `principal` and `started_at` swap with no error.
    - **Fix:** Use keyword arguments.
    - **Size:** 2 lines.

12. **NIT, B3 change.**
    - **Where:** `src/pharma_semantic/databricks/tools.py:362-365`, `457-467` and `482-487`.
    - **What is wrong:** `UcContext.objects` and `metric_views` are `tuple[dict[str, Any], ...]`. `_docs` returns a bare 3-tuple. Rows are read by position, `r[0]` to `r[4]`.
    - **Fix:** Use a frozen dataclass for a metric view and one for the docs result.
    - **Size:** about 10 lines.

13. **NIT, B3 change.**
    - **Where:** `report.py:148` (`Priced`, read as `[2]` at line 326), `route.py:45` (`_Read`), `scores.py:62` (`Schema`), and `context.py:157-158`.
    - **What is wrong:** The first three are bare tuple aliases read by position. `context.py` also calls the private `route._view_sources` and `route._reads` from another module.
    - **Fix:** Turn the aliases into NamedTuples, and make the two route helpers public.
    - **Size:** about 10 lines.

14. **NIT, older code plus B3.**
    - **Where:** `scripts/live/deploy_layers.py`, and `scripts/live/ready.py:99`.
    - **What is wrong:** In `deploy_layers.py`, `platform` is a `str` instead of `Platform`, and `Outcome.status` is a `str` holding "pass", "fail" or "slow". In `ready.py`, `_unread` returns a bare tuple.
    - **Fix:** Use `Platform`, a `Literal` for the status, and a NamedTuple for `_unread`.
    - **Size:** about 6 lines.

**Question, B3 change.** `src/pharma_eval/scoring/context.py:52-60`: `TokenUsage` parses a repr string with `ast.literal_eval`, but the current writers (`loop.py:116`, `runner.py:300`) only write `Usage.as_dict()`. If no B2 raw log holds a repr string, this is defensive code for a case the plan does not name, and the validator can go. I could not check, because B2 records are off limits.

**Later:**
- The report keeps only `B2_ARMS` (`report.py:383`, `411` and `537`), so T and K rows never reach any table, including B4, C1 and C3. This is theme 4.
- `_question_means` and `consistency` hard-code the replicate strings "1" and "2" (`report.py:369`).

I did not check: I ran no tests, did not audit the `scripts/b2` diff, and did not read `docs/b3/benchmark-design.md` or B2 records, and no command was denied.
