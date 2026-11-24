# Databricks semantic layer

This folder holds the arm D layer for phase P4a. `pharma-dbx compile` writes every file here from the shared knowledge and the C1 manifest. Only this README is written by hand. Do not edit the generated files. Change the knowledge or the compilers, then compile again.

## Regenerate

```bash
uv run pharma-dbx compile --manifest <manifest.json> --data <generator data dir>
```

- **Inputs:** The compiler reads `semantic/shared/knowledge/`, the manifest, the reference rows under `<data>/knowledge/` and the dev questions in `eval/questions/dev.yaml`.
- **Determinism:** The output has no timestamps and every list is sorted. Two runs on the same inputs write the same bytes.
- **Current inputs:** The committed files were compiled from the test fixture manifest, `tests/pharma_semantic_shared/fixtures/manifest.json`. Compile again once the generator writes the real manifest.

## Contents

| Path | What it holds |
| --- | --- |
| `sql/00_schemas.sql` | The `metrics`, `ref`, `tools` and `memory` schemas in the `pharma_semantic` catalog. |
| `sql/10_uc_comments.sql` | Table and column comments for the ratified tables. |
| `sql/20_constraints.sql` | Informational primary and foreign keys on the Delta tables. |
| `sql/30_certification.sql` | `system.certification_status` tags on tables and metric views. |
| `sql/40_governance.sql` | The mask and row filter functions, then the direct masks and row filters. |
| `sql/41_governance_abac.sql` | The ABAC variant of the same controls. |
| `sql/50_reference_load.sql` | Reference sets, policies, table status and the prior decision memory. |
| `sql/60_functions.sql` | The UC functions that mirror the arm N tools. They use a recursive CTE. |
| `sql/61_functions_bounded.sql` | A fixed-depth fallback for the trace and lead time functions. |
| `sql/70_metric_views.sql` | The metric views. Their YAML is also in `metric_views/`. |
| `sql/80_domain_tags.sql` | The tags that place tables and metric views in their domains. |
| `genie/serialized_space.json` | The Genie Agent space. |
| `genie/space.json` | The create and update request body for the space. |
| `knowledge/domains.json`, `knowledge/pages.json` | UC Domains and Pages. |
| `uc_metadata.json` | The UC metadata dump that the snapshot hashes. |
| `deploy_plan.json` | Every deploy step in order. |
| `compile_report.md` | Counts, Genie limits, what was left out of the space and why. |
| `snapshot.json` | The C4 layer snapshot. |

## Deploy

```bash
uv run pharma-dbx deploy --dry-run --var WAREHOUSE_ID=<id> --var PARENT_PATH=<path>
```

Deploy runs `deploy_plan.json` in three phases:

1. **build:** The build phase creates the schemas, loads the reference tables and creates the functions and metric views.
2. **metadata:** The metadata phase writes comments, constraints, certification tags, governance and domain tags.
3. **knowledge:** The knowledge phase creates or updates the Domains, the Pages and the Genie space.

Only the dry run exists. It prints each step and makes no calls. The live client is a stub until G3.

### Deploy is idempotent

Deploy is safe to run again and again. A second run leaves the layer in the same state as the first.

- **SQL objects:** The SQL uses `CREATE SCHEMA IF NOT EXISTS`, `CREATE OR REPLACE`, `COMMENT ON` and `SET TAG`. Each of these overwrites the earlier value.
- **Constraints:** Each foreign key is dropped with `DROP CONSTRAINT IF EXISTS` before any key is added. Each primary key is then dropped the same way, and then the keys are added again.
- **Masks and row filters:** Each column mask and row filter is dropped before it is set. `DROP MASK` and `DROP ROW FILTER` do nothing when there is none.
- **API objects:** Each API step creates the object, or updates it with the `update_method` and `update_path` in the plan when it already exists. The Genie space update needs `--var GENIE_SPACE_ID=<id>` after the first run.

### Re-run metadata after every data load

A data reload overwrites the table and column comments and tags. Deploy therefore runs the metadata phase on every run, after the build phase. After a reload on its own, re-apply only the metadata:

```bash
uv run pharma-dbx deploy --dry-run --only metadata
```

The loader reads `PHARMA_STAGING_VOLUME_PATH` and `FABRIC_WORKSPACE_NAME`. Run the metadata phase after each load that uses them.

### Options

- **`--governance direct|abac`:** The flag picks one governance variant. The default is `direct`. Apply only one variant to a workspace, because a direct mask and an ABAC mask on the same column conflict.
- **`--var KEY=VALUE`:** The flag fills a `{{KEY}}` placeholder. The plan uses `WAREHOUSE_ID`, `PARENT_PATH`, `PAGE_OWNER_ID` and `GENIE_SPACE_ID`.
- **`--only build|metadata|knowledge`:** The flag runs one phase.

## Snapshot

```bash
uv run pharma-dbx snapshot
uv run pharma-dbx snapshot --serialized-space <exported space.json>
```

The snapshot hashes the Genie `serialized_space`, the UC metadata dump and the metric view YAML. With `--serialized-space` it hashes a space exported from the workspace instead of the compiled one.

## Arm D tools

`pharma_semantic.databricks.tools` holds `uc_describe` and the four mirrored tools. Each one runs one `SELECT` as the question's principal and returns a C3 envelope. To wire them, the harness calls `configure(<Databricks SqlBackend>, (SqlExecutionError,))` and sets `impl: py:pharma_semantic.databricks.tools:tool_handler` in `eval/config/arms.yaml`. `genie_ask` belongs to the harness.

## Preview features

The layer relies on these features. Confirm each one at G3.

- **Recursive CTE:** Recursive CTEs need DBR 17.0. Their support inside a SQL function is unverified. `61_functions_bounded.sql` is the fallback.
- **Metric view agent metadata:** Display names, synonyms and formats need DBR 17.3.
- **ABAC:** ABAC policies are in Beta.
- **Pages and Domains:** Both are previews. Their REST shapes are assumptions.
- **Genie space fields:** Column configs, join specs, snippets and benchmarks follow the version 2 export. Their shapes are assumptions.
