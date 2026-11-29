# Brief: q-business-spec

**Track:** Q, step B-3 of proposal section 9. **Branch:** `wp/q-business-spec`. **Written:** 2026-11-28T00:24:25Z by the lead.

## Goal

Generate two author inputs and test them.

- `docs/b2/business-spec.md`: compiled from the knowledge YAML in `semantic/shared/knowledge/`. It holds the glossary, the ratified metrics, the business rules, the policies, the join paths, the table status, the org roles and purposes, and the system of record for each fact, as a business owner would write them. Read proposal 5.3 "Business spec" and `docs/plans/codex-questions.md` Part 2 section 3 for what authors use it for.
- `docs/b2/data-dictionary.md`: every table with its columns, types, comments and row counts, from the manifest that `pharma_data.generate.generate` writes.

Question authors write only from these two files, so they must be complete and must hold nothing from B1.

## Acceptance rules

1. **Business spec freshness:** A test renders the business spec from the knowledge YAML and fails when the committed `docs/b2/business-spec.md` differs.
2. **Data dictionary freshness:** A test generates the seed-42 data set into a temp folder, renders the data dictionary from its `manifest.json` and fails when the committed `docs/b2/data-dictionary.md` differs. It must not read the git-ignored `data/` folder, because CI has none.
3. **Spec coverage:** Every glossary concept, metric, business rule, policy, join path, table status entry, role and data product in the YAML appears in the business spec. One table-driven test over the item kinds.
4. **System of record:** For each data product, the spec lists its tables of record, each with its platform. The platform comes from the table's namespace in `platforms.yaml`. A table that `table_status.yaml` marks stale or deprecated shows that status and its reason, and the spec names the table of record to use instead where the YAML gives one. One test checks one Databricks table, one Fabric table and the stale claims copy.
5. **Names as the author reaches them:** Every table name in both files is fully qualified and lower case, as `duck.py` and the route key format name them (design section 6 "Names"): `pharma_demo.<schema>.<table>` for Databricks and `supply_demo.dbo.<table>` for Fabric. The `${PHARMA_DBX_DATA_CATALOG}` and `${FABRIC_LAKEHOUSE_NAME}` placeholders never appear.
6. **Leak test:** One test greps both committed files and fails on any of these:
   - a B1 question id from `eval/questions/*.yaml`, as a whole word;
   - an evidence cite, in the form the B1 question files use;
   - a sibling repo or transcript path, such as `knowledge-layer-results`, `~/projects`, `transcripts/` or `.jsonl`;
   - a B1 key value from `eval/golden/golden_answers.json` and `eval/golden/holdout_answers.json`. A string value counts when it has 4 or more characters, matched as a whole word and case-insensitive. A number counts when it has a fractional part or 4 or more significant digits, matched as a whole token, except a whole number from 1900 to 2100, which reads as a year. State this rule in the test's docstring.

## Paths

```paths
scripts/b2/spec_docs.py
docs/b2/business-spec.md
docs/b2/data-dictionary.md
```

Tests go in `tests/scripts/`, in a new file such as `tests/scripts/test_spec_docs.py`. Do not use the `test_b2_` prefix, because the launch script refuses an unpinned `test_b2_` file. The scripts package has no line budget, so the generator lives in `scripts/b2/spec_docs.py`. The test ratio still applies: at most 1.2 test lines per source line.

## How to write the committed docs

There is no open `uv run python`, so nothing can run the generator by hand. Have each freshness test also write its rendered text into its `tmp_path` and name that path in its failure message. Read that file and write it into `docs/b2/` with the Write tool. Do not add a CLI, flag or setting for this.

## Design notes

- Load the YAML through the existing typed loaders in `src/pharma_semantic/shared/` (`knowledge.py`, `knowledge_files.py`, `knowledge_model.py`). Do not write a second YAML parser. Do not change those modules.
- Render plain Markdown with headings per section and tables or bullet lists. No templating library.
- Write the spec in business words. Show each metric's ratified definition, because S3 questions need it. Leave out layer mechanics that are not business facts, such as Genie or Neo4j settings.

## On a leak test hit

Do not edit the knowledge YAML. Track L owns it. Do not add an exception list to the leak test. If the leak test fails on real YAML content, stop and report each hit with its YAML file, its field and the matched value, so the lead can rule. Return the branch with the leak test committed and failing, and say so plainly.

## Docs to update

The two generated files. Nothing else.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Push `wp/q-business-spec` and run `uv run python scripts/b2/ci_wait.py wp/q-business-spec <full sha> < /dev/null` in the background. It must exit 0.

## Expected size

About 200 lines of generator and 150 lines of tests, plus the two generated docs. Design estimate 4 to 6 hours.

## Rulings already made

- The system of record comes from `data_products.yaml` (its header says only listed tables are authoritative), the namespaces in `platforms.yaml` and `table_status.yaml`. Proposal section 6 has Track L add the system of record and the crossing keys to the YAML where they are missing. That is not this branch.
- The data dictionary renders from the manifest the generator writes, as proposal 5.3 says. The test makes that manifest from seed 42 in a temp folder.
- The B-4 generator change later re-renders the data dictionary in its own branch.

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
