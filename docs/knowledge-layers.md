# Knowledge layers

![Knowledge compile](images/knowledge-compile.svg)

One shared knowledge source feeds both semantic layers. The source lives in `semantic/shared/knowledge/` as YAML. `pharma-knowledge` validates it against the C1 manifest and imports the reference sets. `pharma-dbx` compiles it into Unity Catalog metadata, metric views, UC functions and a Genie space. `pharma-neo` loads it into a Neo4j graph. Each layer writes a snapshot hash that the freeze records. The two layers expose mirrored tools, so arms D and N get the same knowledge through different platforms.

Related docs: [architecture.md](architecture.md), [pipeline.md](pipeline.md), [evaluation.md](evaluation.md), [runbooks/local-dev.md](runbooks/local-dev.md), [runbooks/fabric-databricks.md](runbooks/fabric-databricks.md), [runbooks/neo4j-aura.md](runbooks/neo4j-aura.md) and [runbooks/eval-and-teardown.md](runbooks/eval-and-teardown.md).

## The shared knowledge

`semantic/shared/knowledge/` holds 13 YAML files.

- **`domain.yaml`:** The file defines about 30 business concepts and the standards they align with, such as FHIR, IDMP, NDC and GS1. Each concept has a definition, synonyms, id prefixes and the tables and columns it maps to. The file also lists the relationships between concepts.
- **`semantic_model.yaml`:** The file holds the semantic models in OSI 0.1.1 form. Each model lists its datasets, fields, AI context and metrics.
- **`metric_links.yaml`:** The file links 11 metrics to the measures they compute and the team that ratified them. `paid_rate_rep_v1` is an unratified variant of `paid_rate`.
- **`business_rules.yaml`:** The file holds the business rules, such as BR-SUB-01 for approved substitutes and BR-LEAD-01 for lead times.
- **`join_paths.yaml`:** The file holds the join paths. Examples are the cross-platform NDC join, which strips dashes, and the bill-of-materials walk with a maximum depth of 10.
- **`policies.yaml`:** The file holds the five policies, POL-DUA-01 to POL-AGT-05. Each policy has an effect of `deny`, `allow_only` or `mask`. A policy can also carry purpose keywords, an implementation note and auditor flags.
- **`data_products.yaml`:** The file holds the data products and their reports. Each product id is both the Databricks domain id and the Neo4j node id.
- **`org.yaml`:** The file holds 6 teams and 5 roles.
- **`platforms.yaml`:** The file holds the naming rules for Databricks and Fabric, including the federated name `supply_demo`.
- **`reference_sets.yaml`:** The file defines 11 reference sets. Six come from the generator's `data/knowledge/` files, such as `supply_contracts` and `lead_times`. Five come from warehouse tables, such as `reject_codes` and `ndc_crosswalk`.
- **`table_status.yaml`:** The file marks 4 tables as deprecated and names each replacement. It also marks 9 tables as sandbox.
- **`table_descriptions.yaml`:** The file holds curated descriptions for 6 tables. Other tables keep their warehouse comment.
- **`warehouse_metadata.yaml`:** The file freezes the original table comments and not-null columns. The base tools serve these values.

Concept ids, product ids and policy ids stay the same in both layers. That shared id lets a reader trace one fact from the YAML to a UC page and to a graph node.

## Validate and import: pharma-knowledge

Run these commands before either layer compiles.

- **`pharma-knowledge validate`:** The command loads the YAML into typed objects and checks its shape. It then resolves every table, column, metric, concept, role and rule against `data/manifest.json`. Errors block the freeze. Warnings flag gaps in coverage. The command also flags names left over from the original experiment, such as `PHARMA_DEMO.`.
- **`pharma-knowledge contracts`:** The command writes `contracts/tables.json`. Names, types, row counts and hashes come from the manifest. Table comments and not-null columns come from `warehouse_metadata.yaml`. Column comments are always null. A `governance` block serves the builders and the auditor, and the base tools never show it.
- **`pharma-knowledge import-reference`:** The command checks the sha256 of each `data/knowledge/` file against the manifest. It checks each row against `reference_sets.yaml`. It then writes `semantic/shared/knowledge/reference/<name>.json` and an `index.json` that records the manifest hash.

## Databricks layer: pharma-dbx

`pharma-dbx compile` reads the manifest, the knowledge, the dev questions and the reference rows. It takes the reference rows from `--data` with hash checks, or from the imported reference files. It writes everything to `semantic/databricks/` by default. The committed copy is compiled from the test fixtures, and a test checks it. Real-data compiles go to the gitignored `data/semantic/databricks/` with `--out`. The output is deterministic, so two runs on the same inputs write the same bytes.

### Compiled files

- **`sql/00_schemas.sql`:** The file creates the `metrics`, `ref`, `tools` and `memory` schemas in `pharma_semantic`.
- **`sql/10_uc_comments.sql`:** The file sets rich table and column comments from the concepts, descriptions and rules.
- **`sql/20_constraints.sql`:** The file sets informational primary and foreign keys from the join paths.
- **`sql/30_certification.sql`:** The file sets the `system.certification_status` tag on tables and ratified metric views.
- **`sql/40_governance.sql`:** The file creates the governance functions and sets the column mask and row filter on each table.
- **`sql/41_governance_abac.sql`:** The file holds the ABAC variant of the same controls.
- **`sql/50_reference_load.sql`:** The file loads the reference sets, policies, table status and prior decisions into tables.
- **`sql/60_functions.sql`:** The file creates the four mirrored UC functions. They walk the bill of materials with a recursive CTE.
- **`sql/61_functions_bounded.sql`:** The file holds a fixed-depth version of the trace and lead time functions. It is a fallback for a workspace without recursive CTE support.
- **`sql/70_metric_views.sql`:** The file creates the 11 metric views from `metric_views/*.yaml`.
- **`sql/80_domain_tags.sql`:** The file tags each table and metric view with its domain.
- **`genie/`:** The folder holds the Genie space. `serialized_space.json` is the readable form, and `space.json` is the API request body.
- **`knowledge/`:** The folder holds `domains.json` and `pages.json`. The compile writes 7 domains and 28 pages.
- **`uc_metadata.json`:** The file records every comment, constraint, certification tag, governance control, function and domain.
- **`deploy_plan.json`:** The file lists every deploy step in order.
- **`snapshot.json`:** The file holds the layer snapshot hash.
- **`compile_report.md`:** The file reports counts, Genie limit use, trims and the objects left out of Genie.

### Genie space

The space holds the certified tables, the ratified metric views, the mirrored functions, text instructions and knowledge snippets. Example SQL comes from the dev questions DEV01 to DEV10. DEV08 has no example, because it expects a refusal. The space leaves out deprecated and sandbox tables, `pathpt_lvl`, `paid_rate_rep_v1` and the bounded functions. The compiler checks Genie's limits. A space over the limit of 200 knowledge store snippets fails the compile with a `CompileError`. The error lists the biggest contributors. The current compile uses 40 of 50 data sources.

### Deploy

`pharma-dbx deploy` runs `deploy_plan.json` in three phases.

- **Build:** The build phase creates the schemas, loads the reference sets and creates the governance functions, the UC functions and the metric views.
- **Metadata:** The metadata phase sets comments, constraints, certification tags, governance controls, tag policies and domain tags. The tag policies run before the domain tags. A data reload can wipe this metadata, so deploy re-applies it on every run.
- **Knowledge:** The knowledge phase creates the domains, pages and the Genie space. Deploy finds the Genie space by `GENIE_SPACE_ID`, or by the same title and parent path. It updates a found space with PATCH and creates a new one with POST.

> **Known today (2026-11-24):** The Pages API is gated at the account level, so the live deploy skips the `pages` section. Every other section is deployed.

Every step is safe to run again. `--dry-run` prints the steps without running them. `--only build|metadata|knowledge` runs one phase. `--governance direct|abac` picks the governance variant, and `direct` is the default. The `abac` variant creates the governed tag `pharma_governance` in its first step, before its policies. The tag allows only the values `pol_phi_02` and `pol_ic_03`, which are the policy ids in use.

## Neo4j layer: pharma-neo

- **`pharma-neo render`:** The command renders `semantic/neo4j/schema.cypher` and `semantic/neo4j/load.cypher` from `src/pharma_semantic/neo4j/model.py`. The model defines 39 node labels, each with one key and a uniqueness constraint. A test checks that the rendered files match the model.
- **`pharma-neo build`:** The command builds a plan, then loads it into the graph. The plan adds a `Layer` node with the as-of date, manifest hash and seed. It then adds the catalog, the semantics, the supply network and the reference sets.
- **`pharma-neo check`:** The command compares the graph with the plan and with the source row counts.
- **`pharma-neo snapshot`:** The command writes a deterministic Cypher export to `semantic/neo4j/snapshot/layer.cypher`. It also records the SHA-256 of that export.
- **`pharma-neo serve`:** The command answers arm N tool calls as JSON lines on stdio. The harness itself calls the same tools in process.

### Graph contents

- **Catalog:** The catalog part reads the manifest and adds databases, schemas, tables and columns.
- **Semantics:** The semantics part adds concepts, standards, metrics, rules, policies, join paths, data products, reports, teams and roles. Links between concepts use a dynamic relationship type taken from `domain.yaml`.
- **Supply:** The supply part adds the bill of materials from the Fabric tables. Rows whose validity has ended become `WAS_COMPONENT_OF`. All other rows become `COMPONENT_OF`.
- **Reference:** The reference part adds typed nodes such as `SupplyContract`, `State`, `LeadTime` and `DecisionTrace`. It reads the imported reference files. The build fails with `ReferenceDataError` when `pharma-knowledge import-reference` has not run.

The load runs `schema.cypher` first, then nodes, then relationships. Each load uses UNWIND batches of 1000 rows. Every write is a MERGE on the node key, so a rebuild is safe. A final prune deletes managed nodes that are no longer in the plan.

`semantic/neo4j/tools.cypher` holds the queries behind the arm N tools. `checks.cypher` and `snapshot.cypher` hold the check and export queries. The connection comes from `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD` and `NEO4J_DATABASE`.

## Snapshots and the freeze

- **Manifest hash:** The manifest hash ties every artifact to one data set. It appears in the golden answers, the reference index, the Databricks compile report and the graph's `Layer` node.
- **Databricks snapshot:** `snapshot.json` hashes three parts as canonical JSON: the Genie space, the metric views and the UC metadata. It then hashes the three part hashes together into one `sha256:...` value. `pharma-dbx snapshot` recomputes it from the compiled files or from an exported Genie space.
- **Neo4j snapshot:** `layer.cypher` is a sorted export of the graph. Its SHA-256 identifies the graph state.
- **Freeze check:** `pharma-eval run` checks the manifest hash against `eval/golden/golden_answers.json`. For arm D, it also requires `--layer-snapshot D=sha256:...` and compares it with `semantic/databricks/snapshot.json`. A mismatch stops the run before it connects to anything.

## Mirrored tools

Both layers offer the same four tools with the same inputs. Arm N reads the graph. Arm D calls a UC SQL function.

| Arm N tool | Arm D tool | UC function | Inputs |
| --- | --- | --- | --- |
| `trace_supply_exposure` | `uc_trace_supply_exposure` | `pharma_semantic.tools.trace_supply_exposure` | `supplier_id`, optional `material_id` |
| `get_lead_times` | `uc_get_lead_times` | `pharma_semantic.tools.get_lead_times` | `material_id`, `finished_good` |
| `get_reference` | `uc_get_reference` | `pharma_semantic.tools.get_reference` | `set_name`, optional `key` |
| `check_policy` | `uc_check_policy` | `pharma_semantic.tools.check_policy` | `tables`, `role`, `purpose` |

- **Shared schemas:** `src/pharma_semantic/shared/tool_contract.py` defines the inputs once. Both tool sets use those schemas.
- **Shared source:** The rules, reference rows and policy text come from the same YAML and the same imported files. The two tools therefore return the same facts.
- **Output shape:** Arm N returns nested JSON from the Cypher in `tools.cypher`. Arm D returns the function's result rows.
- **Execution:** Arm D handlers run one SELECT as the role principal. UC masks and filters apply to that statement, and it appears in `meta.sql`. Arm N tools run Cypher, so their `meta.sql` is empty.
- **Context:** Arm N's `get_context` has no single arm D twin. Arm D covers the same need with `genie_ask` and `uc_describe`.
