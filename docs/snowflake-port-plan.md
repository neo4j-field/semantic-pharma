# Snowflake port plan

This plan replaces Databricks with Snowflake as the commercial platform and as the home of arm D. Fabric and Neo4j stay as they are. The deck copy follows the code.

## Decisions so far

- **Arm D layer:** Snowflake semantic views, Cortex Analyst and Horizon governance replace Unity Catalog metadata, metric views and Genie.
- **Topology:** Snowflake holds the 29 commercial tables. Fabric holds the 14 supply tables.
- **Deck:** Edit a copy of the existing 76 slide deck. Results stay marked as pending until new batches run.
- **Live access:** The owner can run live loads and batches. Code is tested offline first.

## Concept map

| Databricks piece | Snowflake piece |
|---|---|
| `pharma_demo` catalog, 6 schemas | `PHARMA_DEMO` database, 6 schemas |
| UC volume staging, `COPY INTO` | Internal stage, `COPY INTO` from parquet |
| Serverless SQL warehouse | Virtual warehouse, one per role or one shared with `QUERY_TAG` |
| Service principal per role | Service user per role with key pair auth and a custom role |
| UC grants | Snowflake grants on database, schema and table |
| Column mask and row filter | Masking policy and row access policy |
| Certification tags | Object tags |
| Table and column comments | `COMMENT` on table and column |
| Metric views (11) | Semantic views with metrics and dimensions |
| Genie space | Cortex Analyst over the semantic view, called through its REST endpoint |
| Mirrored UC functions (4) | SQL UDFs, UDTFs or stored procedures |
| `supply_demo` foreign catalog over OneLake | Open question, see below |
| `system.query.history` audit | `QUERY_HISTORY` with a per-run `QUERY_TAG` |
| AI Gateway for model calls | Direct Anthropic API, or Cortex if the model is offered there |
| Databricks SDK auth | Snowflake connector or Snowpark with key pair auth |

## Open design questions

1. **Federation to Fabric.** Databricks reads OneLake in place through a foreign catalog. Snowflake has no identical feature. The candidates are Iceberg tables over OneLake through an external volume, or a second query path where the agent calls Fabric through its own tool. The second path matches the deck, which shows two separate tool sets. The choice changes the join story for arm D, so decide it before porting the tools.
2. **Model route.** The harness sends every call through the Databricks AI Gateway. Pick the replacement before touching `llm.py` and `gateway.py`.
3. **New dependency.** `snowflake-connector-python` and likely `snowflake-snowpark-python` need approval under the repo rules.
4. **Recursive CTE trap.** Snowflake supports recursive CTEs, unlike the Fabric endpoint. The Q6 story still holds for Fabric, but check that arm W on Snowflake alone does not weaken the traversal contrast.
5. **Dialect.** The generator, golden answers and SQL guard assume Databricks SQL in places. Check `pharma_load/dialects.py`, `sql_guard.py` and the golden DuckDB checks.

## Work packages

Each package stays within one review round, about 400 changed lines, tests first. Packages 2 to 5 can run in parallel once package 1 lands.

1. **Settings and dialect.** Add Snowflake settings to `.env.sample` and `pharma_settings`. Add the Snowflake dialect to `pharma_load/dialects.py` and the type map in `sqltypes.py`.
2. **Infra.** New `pharma_infra/snowflake`: database, schemas, warehouse, role users, grants, masking and row policies. Replace the Databricks smoke checks. Port `infra/databricks/sql/*.sql` to `infra/snowflake/sql/`.
3. **Loader and verify.** Replace `databricks_loader.py` with a stage and `COPY INTO` loader. Port `verify.py` and `verify_catalog.py`. Update the fingerprint.
4. **Semantic compiler.** New `pharma_semantic/snowflake` that compiles the shared knowledge into semantic view DDL, comments, tags, policies, the four mirrored functions and a deterministic snapshot hash. Retire the Genie and Pages code paths.
5. **Harness arm D.** Replace `genie.py` with a Cortex Analyst client. Update `arm_tools.py`, `arm_adapters.py`, `sql_backends.py`, `principals.py`, `governance_check.py` and the auditor's evidence source.
6. **Docs, contracts and tests.** Rename Databricks references across `docs/`, `contracts/`, `eval/config/arms.yaml` and the SVG diagrams. Keep the offline checks green: `uv run pytest`, `ruff check`, `ruff format --check`, `mypy`.
7. **Live bring-up.** Smoke, then pilot, then the full 300 run batch. The owner runs these.
8. **Deck.** Copy the deck, swap Databricks and Genie wording for Snowflake and Cortex, redraw the architecture slides, and fill results after package 7.

## Risks

- About 94 source files and 14,000 lines touch Databricks. Expect several pull requests.
- Cortex Analyst behaves differently from Genie, so arm D scores will differ. The earlier numbers in the deck cannot be reused.
- The freeze fingerprints change with every layer edit, so the pilot and freeze must be redone.
