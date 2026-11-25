# LangGraph and model integration proposal

**Design requirement.** Use maintained framework integrations and SDKs for model adapters, MCP clients, HTTP transport, response and stream parsing, and the agent loop. Use the framework’s supported configuration and hooks for benchmark-specific behavior. Project code owns configuration, benchmark tools and policies, role context, grading, and records. A compatibility gap that would require implementing any of those library responsibilities blocks the proposed design. Document the gap and review the available alternatives before implementation.

**Goal.** Remove direct Anthropic SDK imports and calls from benchmark code. Select a maintained model integration through configuration and use it for evaluation and grading. The installed integration may use the Anthropic SDK as a transitive dependency. Use the same model configuration, questions, data snapshot, role permissions, and scoring rules across arms W, D, and N. Treat the original runs and settings as historical reference. [Evaluation design](docs/evaluation.md), [Project dependencies](pyproject.toml)

**Why LangGraph.** The `ai-gateway` branch already sends model calls through the Gateway, so the move is not needed for auth. Its value is that maintained libraries take over code the project owns today: the agent loop, the model adapter, MCP tool loading, and tracing. Configuration can then select the model integration. This holds only if the framework enforces the benchmark rules under “Benchmark behavior to preserve” through supported controls. If those rules need a custom loop expressed as a graph, the project still owns the loop and gains a dependency.

**Fallback.** If Phase 1 does not qualify an integration, keep the current loop and the `ai-gateway` client behind the `LLMClient` seam for the next batch. That client imports the Anthropic SDK directly, so record the goal as deferred along with the gaps that blocked it.

**Build and validate in separate Git worktrees with multiple agents.** The coordinating agent pins the current benchmark baseline and preserves the useful Gateway test fixtures from the `ai-gateway` worktree. The existing request path and loop serve as references for parity checks. Give the model integration, agent, and benchmark validation work separate branches, worktrees, and output directories. Cross-review changes before integration. For the pilot, pin the Gateway comparator and the validated LangGraph candidate in separate worktrees. Start both from the same committed benchmark policies and scoring. Run each from its own lockfile, environment, and results directory.

**Pilot environment.** Evaluation only reads shared data. The role principals hold read-only grants, and the SQL guard allows only `SELECT`. Both harnesses use the frozen snapshot in the main project’s catalogs, warehouse, Fabric Lakehouse, and Aura instance. Each gets a dedicated Genie space, `.env` file, and results directory. Moving resource names into settings and templates runs in parallel and stays outside the pilot’s critical path.

**Size.** Qualifying a maintained model integration is Medium. The full LangGraph rollout is Large and includes the three-arm pilot. The separate resource-name track is Large on its own.

**Paid calls.** Live probes and the pilot bill the model and Databricks. Estimate each run’s cost from the prices in `harness.yaml` and get approval before running it. The sizing assumes Claude Opus 5.5 is available through AI Gateway in the target Azure Databricks workspace and batch evaluation keeps its CLI entry point.

## Proposed architecture

Use a framework-provided agent on LangGraph for arms W, D, and N. Register the existing benchmark tools through the framework’s supported tool interface and pass the per-question role context through its supported context mechanism. Use built-in controls and supported hooks for benchmark policies such as the turn cap and tool order. The framework owns model and tool iteration, conversation state, and tool-result correlation. [Current agent loop](src/pharma_eval/agent/loop.py), [Evaluation design](docs/evaluation.md), [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)

Use the selected maintained model integration for both the agent and the blind grader. For a compatible Claude Messages integration, configure the Databricks AI Gateway endpoint and use Databricks SDK unified OAuth with `DATABRICKS_CONFIG_PROFILE` through the integration’s supported auth configuration. Verify that each HTTP attempt is signed, including retries after refresh, and carries the configured request tags. Record `llm.endpoint` separately from the model identifier. [Harness settings](eval/config/harness.yaml), [Databricks Messages API](https://learn.microsoft.com/en-us/azure/databricks/machine-learning/model-serving/query-anthropic-messages)

### Application integration

- **Share model configuration.** Use the framework’s public model interface across `pharma-eval`, `pharma-score`, and the Gateway check. Keep the grader endpoint override and credential-free, redacted request inspection through supported diagnostics. Record the integration, version, endpoint, and model settings with the batch. [Evaluation CLI](src/pharma_eval/agent/cli.py), [Scoring CLI](src/pharma_eval/scoring/cli.py)
- **Use framework-provided structured output.** Pass the grader’s JSON Schema through the integration’s supported interface. With `ChatAnthropic`, call `with_structured_output` with `method="json_schema"`. Assert that the request carries `output_config.format` and no `tool_choice`. Opus 5.5 returns a 400 for a forced `tool_choice`. The grader owns its prompt, scrub rules, and mapping from the validated response to a grade. [Existing grader](src/pharma_eval/scoring/grader.py)
- **Map framework results into benchmark records.** Read framework responses, metadata, and events to record text, tool calls, usage, and stops. Preserve `end_turn`, `tool_use`, `max_tokens`, and `refusal` behavior. A truncated or refused turn ends the question. An unmapped stop ends the question with the original reason recorded for diagnostics. Keep signed history in the framework’s model and agent path. Pin the message content format the integration returns, so a library update cannot change the block layout. [Current agent loop](src/pharma_eval/agent/loop.py)

### Qualify the maintained model integration

- **How Claude’s thinking blocks work.** Opus 5.5 always uses adaptive thinking. A response can contain `thinking`, `redacted_thinking`, `text`, and `tool_use` blocks. Read them by type. A `thinking` block carries an opaque `signature` and can have empty display text. With `display: "summarized"`, any readable thinking text is a summary. Use the displayed text for the existing `reasoning` event field and score only the answer. [Opus 5.5 migration guide](https://platform.claude.com/docs/en/models/opus-5-5/migration-guide), [Thinking in tool workflows](https://platform.claude.com/docs/en/build-with-claude/thinking-tool-workflows)
  - After a tool-use turn, append the complete assistant content in the order Claude returned it, including empty or redacted thinking blocks. Then append one user message with the `tool_result` blocks, each carrying its original `tool_use_id`. Keep all earlier turns in the request. Opus 5.5 can use their thinking across successive tool calls. [Handling tool calls](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls)
  - Build the system prompt and ordered tool definitions once per question. Keep the request history append-only, and derive logs from it without changing it. Claude’s prefix check uses the content before each thinking block, including the system prompt, tools, and earlier messages. On Opus 5.5 a changed prefix can return HTTP 400 or be accepted with stale reasoning, so response status alone cannot prove valid replay.
  - Verify outbound replay by comparing the parsed JSON of `system`, the ordered tools, and the previous messages. Assert that only the new turns were appended and that signed blocks are unchanged. Measure cache hits separately using a qualifying repeated prefix and the reported cache usage. [Claude thinking prefix checks](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking/prefix-checks), [Claude prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
  - Probe server-side validation through the AI Gateway with the `thinking-binding-controls-2026-08-01` beta. With `thinking.block_binding.prefix_mismatch_behavior` set to `"error"`, send a valid replay, then change only the system prompt for a negative control while keeping the original signed blocks. Confirm the control returns the specific 400 for a block bound to a different conversation. If probing with the setting unset, that same 400 or a `thinking_mismatch_allowed` entry with reason `prefix_binding_mismatch` confirms detection. Capture diagnostic types and paths when the Gateway returns them. Track client-side replay proof and Gateway enforcement as separate results. [Claude thinking prefix checks](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking/prefix-checks)
  - **If the Gateway shows no mismatch diagnostic, require client-side replay checks for live use.** This covers a Gateway that accepts the changed history and returns neither the 400 nor an `input_transformations` entry. Use a supported hook to assert the outbound history before every live model call. A mismatch records the failed attempt and stops the batch. Record whether Gateway enforcement was detected. If the maintained integration cannot provide this check through a supported hook, record the compatibility gap before proceeding.
  - **If the Gateway accepts the beta, set the check on every live call.** Send `thinking.block_binding.prefix_mismatch_behavior: "error"` on every benchmark and grader call, not only in probes. Record `input_transformations` from each response. Do not leave the field unset. The defaults differ by account age, and on an account that is not enforced, an unset field only records a mismatch. Databricks is not listed in Claude’s platform table for this beta, so the probe above decides whether this applies. [Claude thinking prefix checks](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking/prefix-checks)
- **Evaluate `ChatAnthropic` first for the Messages API.** Pin the tested version. Its formatter rebuilds parts of the request, and there has been a streaming regression involving empty thinking blocks. Use its public tool-binding and structured-output interfaces. Prove that the serialized requests preserve the tool-turn history and that supported auth configuration supplies Databricks OAuth and request tags on every HTTP attempt. Use one qualified integration throughout each benchmark batch.
  - **Test OAuth refresh first.** In the current source, `ChatAnthropic` builds its own HTTP client from `base_url` and a proxy setting. Static `default_headers` is the only auth input found so far. Databricks OAuth tokens expire during a batch, so a token fixed at startup fails partway through. If no supported option signs each attempt with a fresh token, record the gap and apply the fallback.
  - **Test the exact SDK pair.** The project uses `anthropic` 2.13.0, which is built on httpx2. `langchain-anthropic` 1.7.12 requires only `anthropic>=0.120.0`, so the resolver accepts 2.13.0 without a tested guarantee. Run the qualification on the pair the lockfile resolves. [ChatAnthropic integration](https://docs.langchain.com/oss/python/integrations/chat/anthropic), [ChatAnthropic formatter and client source](https://github.com/langchain-ai/langchain/blob/master/libs/partners/anthropic/langchain_anthropic/chat_models.py), [Empty thinking block regression](https://github.com/langchain-ai/langchain/issues/38639)
- **`ChatDatabricks` uses a different wire format.** It supports Chat Completions and the Responses API. Chat Completions rejects the Opus 5.5 grader’s `response_format`. Open Responses uses its own reasoning items and has separate constraints for Claude structured output. Evaluating that path would be a separate model-client change. [Databricks AI Bridge source](https://github.com/databricks/databricks-ai-bridge/blob/main/integrations/langchain/src/databricks_langchain/chat_models.py), [Open Responses behavior](https://learn.microsoft.com/en-us/azure/databricks/machine-learning/model-serving/query-open-responses-models)
- **Use a maintained MCP client wherever MCP is needed.** Databricks-provided MCPs such as `system.ai.genie_one_mcp` and `system.ai.dbsql` expose tools under Unity Catalog grants. The framework’s `langchain-mcp-adapters` package can load MCP tools. The existing Genie SDK path remains the baseline for arm D. Moving `genie_ask` onto Genie One MCP would change the arm being measured and requires a benchmark decision. [Databricks-provided MCPs](https://learn.microsoft.com/en-us/azure/databricks/agents/mcp-tools/built-in-mcp-services)
- **Use framework tracing.** Verify that the MLflow integration captures model and tool calls, including streamed calls where used. Use supported tracing hooks for any additional benchmark metadata. [MLflow LangGraph tracing](https://learn.microsoft.com/en-us/azure/databricks/mlflow3/genai/tracing/integrations/langgraph)

### Benchmark behavior to preserve

- **Turn cap.** Count completed model calls. If the final allowed call returns tool calls with stop reason `tool_use`, dispatch those calls in order and record the results before ending with `max_turns`. A terminal model response on that turn keeps its own stop reason. Check the cap before invoking the model again. Set LangGraph’s `recursion_limit` above `2 × max_turns + 1` as a backstop.
- **Tool order.** Run tool calls one at a time in the order the model lists them. The model stays free to request several calls in one turn. Do not use `parallel_tool_calls=False`. It sets `disable_parallel_tool_use`, which limits the model to one call per turn and changes the behavior being measured. LangGraph’s prebuilt ToolNode runs a turn’s calls concurrently. Verify that a supported framework control can enforce serial dispatch before selecting the agent integration.
- **One model per batch.** Leave server-side refusal `fallbacks` and any fallback middleware off. A refusal ends the question and is recorded, so every arm measures the same model.
- **Retries.** Configure transient model retries through the maintained integration and its SDK. The batch runner retries failed benchmark attempts according to `infra_retries`, with fresh conversation state. Only completed assistant turns enter history. Preserve the current distinction between retryable failures, including 408, 409, and 429, and permanent request errors. A permanent request or thinking-replay failure records the attempt and stops the batch.
- **Records.** Keep the `AgentRun` fields, model and tool events, `ToolCallLog` envelopes, and request tags in their current shapes. Capture serialized outbound request bodies through supported diagnostics for signed replay verification. Build `AgentRun.messages` from the history in the last outbound request, then append the assistant response and any tool results produced on that turn from framework response and tool events. Preserve the existing transcript format. The additional entries record what happened after the final request, including an answer or tool results produced at the turn cap.
- **No checkpointer.** Batch runs do not persist graph state. Add one only if resuming a run mid-question becomes a requirement.

## Databricks guidance for this project

- **Use the API that supports structured grades and configurable reasoning.** Databricks documents `ChatDatabricks` for compatible chat endpoints and shows it with LangGraph. For Opus 5.5, Databricks directs Claude callers to the Messages API, for the reasons under “`ChatDatabricks` uses a different wire format”. The Messages API also exposes `output_config.effort`, so the pilot can evaluate a shared reasoning setting. [ChatDatabricks integration](https://docs.langchain.com/oss/python/integrations/chat/databricks), [Databricks model query guidance](https://learn.microsoft.com/en-us/azure/databricks/ai-gateway/query-model-services#query-model-services-with-native-apis), [Structured outputs](https://learn.microsoft.com/en-us/azure/databricks/machine-learning/model-serving/structured-outputs#structured-outputs-with-anthropic-claude-models), [Reasoning models](https://learn.microsoft.com/en-us/azure/databricks/machine-learning/model-serving/query-reason-models)
- **Keep tool access governed by the caller’s identity.** LangGraph controls execution order. The Databricks SDK already provides OAuth and `WorkspaceClient.genie`, and the SQL connector executes warehouse queries. For the shared-resource pilot, use the existing per-role OAuth principals for Databricks SQL and verify equivalent access to both pilot Genie spaces. The model calls run as the operator’s profile, and the role principals stay data-only. Databricks recommends Genie One MCP for workspace-wide questions and Unity Catalog functions for predefined queries. Use the existing tool set so each arm gets the intended access. [Existing Genie adapter](src/pharma_eval/agent/genie.py), [Databricks SDK Genie reference](https://databricks-sdk-py.readthedocs.io/en/latest/workspace/dashboards/genie.html), [Databricks structured retrieval guidance](https://learn.microsoft.com/en-us/azure/databricks/agents/agent-framework/structured-retrieval-tools)
- **Choose compute for the workload.** Tracing is covered under “Use framework tracing”. Databricks’ recommended path for new hosted agents is Agent Runtime on Databricks Apps with `DurableAgentServer`. For interactive data access, use app user authorization when tools need the user’s Unity Catalog permissions. Keep this benchmark on its CLI. Lakeflow Jobs is the Databricks option if scheduled batch runs are needed later. [MLflow LangGraph tracing](https://learn.microsoft.com/en-us/azure/databricks/mlflow3/genai/tracing/integrations/langgraph), [Databricks agent deployment](https://learn.microsoft.com/en-us/azure/databricks/agents/deploy/), [App authorization](https://learn.microsoft.com/en-us/azure/databricks/dev-tools/databricks-apps/auth), [Databricks Apps best practices](https://learn.microsoft.com/en-us/azure/databricks/dev-tools/databricks-apps/best-practices)

## Pilot environment

The pilot reads the main project’s data. Each harness writes its own results and generates query history only in its assigned Genie space. Evaluation runs no load, deploy, grant, or teardown step.

| Platform | Pilot target |
| --- | --- |
| Databricks | Use the main catalogs, warehouse, and role principals. Clone the same starting configuration into two pilot Genie spaces, one per harness. Verify equivalent access for the benchmark roles and pin each space ID as `PHARMA_GENIE_SPACE_ID` in its harness’s pilot `.env`. |
| Microsoft Fabric | Use the main `SUPPLY_DEMO` Lakehouse and SQL endpoint. Use the service-principal auth mode for pilot checks that assess Fabric role enforcement. The Azure CLI mode runs as the operator and suits connectivity smoke tests. Coordinate the capacity lifecycle with the main project. [Evaluation role principals](docs/evaluation.md#role-principals) |
| Neo4j | Use the main Aura instance and database with the loaded graph. Pin the URI and database in the pilot `.env`. |
| Local files | Give each worktree its own pilot `PHARMA_ENV_FILE` and results directory. Check shell overrides and verify the effective space ID and shared resource targets before each run. |

Genie Ontology learns from query history. Start both pilot spaces with equivalent query-history conditions and record their starting configurations. The two spaces keep each harness’s queries out of the other harness’s history and the main batch’s history. If equivalent starting conditions cannot be established, report the arm D comparison as descriptive and leave its cutover criterion open.

Shared resources keep the catalog names the model sees unchanged. The pilot can then compare harnesses without a renaming confound. Schedule the pilot so it does not share the warehouse with a main batch run, or record the overlap. Warehouse contention changes latency.

## Separate track: configure resource names

This track runs in parallel with the LangGraph work and is not on the pilot’s critical path. A later run needs it to load data, change grants, or use renamed catalogs.

Catalog and resource names are fixed constants today. [Infrastructure names](src/pharma_infra/core/names.py) calls them C1 contract names, fixed on purpose. `pharma_demo`, `pharma_semantic`, `supply_demo`, and `SUPPLY_DEMO` appear in about 130 files across `src`, `semantic`, `eval`, `contracts`, and `infra`. These include committed SQL, metric views, knowledge files, and the Genie space configuration.

- Read every catalog, Lakehouse, workspace, warehouse, Genie space, Aura, and principal name from the `.env` through [the settings loader](src/pharma_settings/__init__.py). `.env.sample` defaults equal today’s names, so the main project’s runs do not change.
- Turn committed SQL, YAML, and knowledge files that name a catalog into templates. The compile and deploy steps render them from settings into `data/`, as `data/semantic/databricks` already holds the deployed compile.
- The grader scrub terms and the auditor’s fairness flags read the catalog names from settings.
- Update C1 in [the semantic execution plan](docs/semantic-execution-plan.md) and the `names.py` docstring.
- Add a test that fails when a literal catalog or resource name appears outside the settings and the templates.
- Catalog names reach the model through tool output and some golden files. A pilot with renamed catalogs shows the model different names, so record the effective names with each run.

### Full isolation

Use this layout for a later run that must write data or grants.

| Platform | Target |
| --- | --- |
| Databricks | Use the existing workspace and metastore with dedicated pilot catalogs named in the pilot `.env`: `pharma_demo_langgraph`, `pharma_semantic_langgraph`, and `supply_demo_langgraph`. Provision a dedicated SQL warehouse, staging volume, Genie space, federation connection, storage credential, and role principals. Pin the warehouse and Genie space by ID. |
| Microsoft Fabric | Use a `semantic-pharma-langgraph` workspace with its own `SUPPLY_DEMO` Lakehouse and SQL endpoint. Point the pilot’s OneLake federation at that Lakehouse. Use the service-principal auth mode for pilot checks that assess Fabric role enforcement. The current Azure CLI mode runs as the operator and is suitable for connectivity smoke tests. If the pilot shares a capacity, coordinate its lifecycle with the main project. [Evaluation role principals](docs/evaluation.md#role-principals) |
| Neo4j | Use a dedicated Aura instance, or a separately permissioned pilot database if the deployment supports one. Pin the URI and database before loading the graph. |
| Local files | Set `PHARMA_ENV_FILE` to a pilot-specific file and use separate build and results directories. Check shell overrides when resolving the effective targets. |

A fully isolated run still shares the main project’s workspace and metastore. Databricks allows one Unity Catalog metastore per region in each account, and every workspace in that region shares it. A separate metastore would need another region, with Opus 5.5 on the AI Gateway and Fabric federation confirmed there, or another Databricks account. A second workspace on the same metastore would still share the catalog namespace and repeat the access connector and federation setup. Dedicated pilot catalogs in the existing workspace are the fastest option, and they depend on the `.env` move above. Grant the pilot role principals only on the pilot catalogs. Keep the benchmark’s schema and table names inside the pilot catalogs so its tools and scoring see the expected layout. [Databricks setup](docs/runbooks/setup-databricks.md), [Unity Catalog metastores](https://learn.microsoft.com/en-us/azure/databricks/data-governance/unity-catalog/best-practices)

Track the IDs of pilot-owned resources for setup and cleanup. Check account- and tenant-level names separately, including role groups, service principals, and the Azure access connector. Give pilot-created objects distinct names and scope grants and cleanup to the pilot inventory. [Databricks role provisioning](src/pharma_infra/databricks/principals.py), [Fabric role provisioning](src/pharma_infra/fabric/principals.py), [OneLake federation setup](src/pharma_infra/databricks/federation.py)

## T-shirt sizing by service

Small means focused wiring or verification. Medium means a bounded change that needs live validation. Large means a core workflow change with several behaviors to preserve.

| Service | Size | Work |
| --- | --- | --- |
| Shared model client | Medium | Qualify a maintained model integration and wire its public configuration into evaluation, grading, and diagnostics. |
| Evaluation agent (`pharma-eval`) | Large | Configure the framework agent and verify the current turn cap, tool order, retry rules, and records. |
| Configuration in the `.env`, separate track | Large | Move hard-coded names into the `.env`, template the committed SQL, YAML, and knowledge files, and update C1. |
| Databricks SQL and Genie, Fabric SQL, Neo4j Aura | Small | Reuse the existing adapters and check routing, permissions, and audit data for each arm. |
| Grading and reporting (`pharma-score`) | Small | Use the shared client for the blind grader and verify structured output, scoring, and replay. |
| Data generation, loading, and infrastructure | Small | Read names from the `.env`. Otherwise use the existing snapshot, deployment, and loading workflows. |
| Pilot environment | Small | Prepare the two pilot environments and Genie spaces, verify role access and starting conditions, and confirm read-only access to shared data. |
| End-to-end pilot | Medium | Run all three arms with both harnesses on a small matched set, and check audit, scoring, and inference metrics. |

## Phased implementation plan

**Worktree baseline.** The offline Phase 1 qualification used `f0d2d5b`. Commit `fdecbcb` is the historical Gateway reference. The quality review starts from `9c8a6b0`, which captures the later benchmark checkpoint and its working changes. Freeze both pilot harnesses from the same reviewed benchmark commit so they share the semantic access rules, scoring, audit, data snapshot and evaluation configuration.

### Quality handoff

**Status.** Paused after the current handoff. The integration worktree is `quality` on `langgraph-quality-integration`.

- Reconciled the comparison notes and Q7 checker behavior from the main checkpoint `0f83c4f`. The two pilot harnesses will start from the same reviewed benchmark and use the same data, access rules, audit and scoring.
- Evaluation and scoring are committed at `6e52e1a` with the latest Q7 reconciliation at `9e2c49b`. Infrastructure and loading are committed at `6c8ad67`. Semantic tooling and framework evidence are committed at `4434f13`, with mixed deployment-plan validation at `328854f`. All three sessions confirmed their worktrees are clean and paused.
- Refactored long modules and tests by responsibility. Grouped SQL and Cypher at statement boundaries, organized recorded evidence by case, and retained the dependency resolution. The line audit found 452 tracked text files, with a maximum of 499 lines.
- The combined branch passed 2,102 offline tests, 33 Gateway probes, 13 framework cases, and W, D and N dry runs. Ruff, formatting, mypy and the offline lockfile check passed. All 11 Neo4j Docker tests passed with the cached local image.
- When work resumes, qualify a maintained Gateway adapter before requesting approval for the bounded live probe. Continue the matched three-arm pilot only after offline integration and live Gateway validation. Verify live resource targets and role identities before an isolated deployment.

### Phase 1 · Qualify a maintained model integration

**Status.** Blocked. Use the existing Anthropic Messages client and loop for the next benchmark batch. The offline Gateway checks reproduced a stale bearer on SDK retry and missing input and cache token counts on split SSE usage. Public framework hooks passed serial dispatch and both turn-cap endings. Exact C3 errors for invalid calls require a further parity check once a model adapter qualifies.

- The pinned Gateway probe passed 33 cases, including reproductions of both failures, and the reference Gateway and grader passed 70 tests. JSON and SSE signed replay passed. Giving the native grader schema a title let it serialize without forced tool choice. [Gateway report](qualification/gateway/README.md)
- The framework probe passed 13 cases across 20 offline runs. The public wrapper sees correlated framework-generated tool errors that callbacks omit. Preserve the existing C3 envelopes and provider-facing schemas through public hooks when an adapter qualifies. [Framework report](qualification/framework/README.md)
- Independent review passed 1,618 tests on the approved snapshot and 1,513 on the historical Gateway reference with the Docker module excluded. The raw historical reference differs in SQL fencing, records, audit and scoring. [Independent review](qualification/phase1-independent-review.md)

The Gateway report records upstream acceptance criteria for per-attempt auth and final-wire inspection and complete split SSE usage. Require offline qualification before requesting cost approval for the live probe. Open Responses is a separate parity evaluation.

- [x] Pin the Gateway reference, the matched comparator and their lockfile for parity checks and the pilot. Identify the reusable Gateway fixtures. Evaluate `ChatAnthropic` for the Messages endpoint and record the tested versions and public APIs for Gateway auth, request tags, tool binding, structured output, and diagnostics. Start with the OAuth refresh and SDK pair checks, because either can block the integration.
- [x] Exercise existing transport fixtures or their equivalents through the maintained SDK’s test transport. Verify streaming assembly, OAuth on retry, rate limits, permanent error handling, usage, and credential-free request inspection. Cover summarized, empty, and redacted thinking blocks.
- [ ] Confirm Opus 5.5 availability. After cost approval, run a live Gateway probe with at least two successive tool-use rounds and a separate structured grade. Use the intended streaming mode. Compare serialized requests for signed blocks, stable system and tool definitions, and ordered results with matching call IDs. Exercise the strict prefix check and negative control. If the Gateway supplies no mismatch diagnostic, demonstrate the required per-call check through a supported hook. [Model availability by region](https://learn.microsoft.com/en-us/azure/databricks/unity-gateway/model-region-availability)
- [ ] Verify configured reasoning effort and token limits on the wire. Confirm that the SDK passes request tags and uses Databricks OAuth on retry after refresh, the grader’s JSON Schema is enforced, and usage reports input, output, cache read, and cache write tokens. Verify a cache hit on a qualifying repeated prefix.
- [x] Confirm that a framework-provided agent can enforce serial tool dispatch and the existing turn cap through supported controls or hooks. Record any unsupported requirement and the available maintained alternatives for review.

**Completion criteria.** A pinned maintained integration passes the model, Gateway, and framework checks. Any unresolved requirement that would require a custom implementation blocks Phase 2. A blocked Phase 1 applies the fallback under “Fallback”.

### Phase 2 · Integrate the framework agent and grader

**Status.** Deferred until a maintained model adapter passes Phase 1.

- [ ] Add and pin the selected framework integration and LangGraph dependencies. Use shared configuration for the evaluation CLI, grader, and Gateway check. Remove application imports and calls to the Anthropic SDK and its direct dependency declaration. Update the lockfile and evaluation runbook. [Dependencies](pyproject.toml), [Evaluation runbook](docs/runbooks/eval-and-teardown.md)
- [ ] Register the existing benchmark tools with the framework agent and wire role context and record mapping through supported hooks. Use the integration’s structured-output API for the grader. Enable supported diagnostics for credential-free request inspection.
- [ ] Compare the framework agent to fixed baseline fixtures. Cover ordered tools, tool errors, refusals, token truncation, unmapped stops, the final allowed model turn, retry behavior, question-level context-window failures, token usage, and transcripts. Include a terminal assistant answer and a final allowed turn that dispatches tools. For both endings, verify the captured outbound request history separately from the completed benchmark transcript. Exercise evaluation dry runs, archived scoring replay, and audit checks. Validate the record schema and compare the behavior that affects the benchmark. Cover tool routing, score and audit inputs, permissions, stop reasons and usage. Document intentional improvements and apply shared changes to both pilot harnesses. Review the source and dependency diff against the design requirement.
- [ ] Repeat the live Gateway probe through the integrated framework agent and grader. Verify the same replay and request behavior and confirm tracing through the supported MLflow integration.

**Completion criteria.** The framework agent and grader pass benchmark parity checks and the live Gateway probe. Model integration, MCP client behavior, HTTP parsing, and agent iteration use maintained libraries.

### Phase 3 · Prepare the three-arm pilot

**Status.** Pending Phase 2 validation.

- [ ] Pin the validated LangGraph candidate in its own worktree alongside the pinned matched Gateway comparator. Verify each worktree uses its own lockfile, pilot `.env`, and results directory.
- [ ] Create the two pilot Genie spaces from the same starting configuration, verify equivalent starting query history and access for the benchmark roles, and pin the space ID in each pilot `.env`.
- [ ] Confirm that evaluation runs no load, deploy, grant, or teardown step. Verify both harnesses use read-only access to the shared data and write results to their own directories.
- [ ] Select pilot questions and freeze the data snapshot, model settings, turn limits, and scoring rules. Record the pilot size as questions, replicates, and arms. Record both commits, the effective resource targets, and each Genie space’s starting configuration and query-history conditions.
- [ ] Set the harness tolerance before the run. Cover answer scores, tool routing, model turns, and token usage.
- [ ] Estimate the pilot cost for both harnesses and get approval.

**Completion criteria.** Both pinned pilot environments are verified, and the tolerance and cost are approved. All three arms are ready to run with the same benchmark inputs and scoring rules. Arm D is ready for a matched comparison when the Genie starting conditions are equivalent.

### Phase 4 · Run the three-arm pilot and cut over

**Status.** Pending pilot readiness and cost approval.

- [ ] Run one coordinated pilot across W, D, and N. Run each question and replicate in both pinned worktrees with the same frozen questions, snapshot, model configuration, role permissions, and scoring rules. Use the assigned Genie space and results directory for each harness.
- [ ] Compare the two harnesses against the preset tolerance. Review model usage and Databricks pricing, tool routing and role enforcement, blind grades, and audit coverage. Resolve discrepancies and rerun the affected checks before cutover.
- [ ] Record protocol changes in the analysis plan. Record the final configuration, adapter, Gateway endpoint, model identifier, resource names, and pricing for the next benchmark batch. [Analysis plan](docs/analysis-plan.md)

**Completion criteria.** All three arms complete the paired pilot. The LangGraph agent stays within the preset tolerance of the current loop, and the audit, grading, permissions, and model usage checks pass before switching the batch runner to LangGraph. A descriptive arm D comparison keeps the cutover criterion open.

### Separate track · Configure resource names

**Status.** Local implementation complete at `445278a` on `langgraph-local-resources`. Independent review led to identity checks for Genie updates and smoke teardown, Fabric API loads, grants artifacts, and Databricks Domains, Pages, and governed tags. The combined branch passed 1,657 offline tests and 11 local Neo4j Docker tests. Ruff and mypy passed. W, D, and N dry runs produced valid C4 records with catalog settings in their transcripts. Live target and identity checks are due before a fully isolated deployment. [Deployment target checks](docs/runbooks/eval-and-teardown.md#separate-deployment-targets)

- [x] Inventory resource names and move the configurable names into settings and templates. Verify that fresh compiles produce valid SQL, deploy plans, metadata and Genie inputs for the selected environment. Update C1, grader scrub terms, and auditor configuration as described under “Separate track: configure resource names”.
- [ ] Before any fully isolated run, confirm its catalog names, resource IDs, and scoped identities. Validate effective load, deploy, grant, and teardown targets against its inventory. Use dry runs where available, and verify its identities can access only assigned resources before loading data or the graph.

**Completion criteria.** The default and renamed configurations produce deployable artifacts with the intended targets. Offline cases verify role access, scoring and audit semantics. The literal-name test passes.

The production batch uses the qualified integration for all three arms. Apply the same compatibility checks and run a matched comparison before switching integrations between batches. Match Genie configuration and query-history conditions for arm D, or record the comparison as descriptive. [Analysis plan](docs/analysis-plan.md)

## Documentation indexes for coding agents

- Databricks documentation, including Agent Bricks and platform APIs. [Databricks llms.txt](https://docs.databricks.com/llms.txt)
- LangGraph Python, including graph state, routing, and persistence. [LangGraph llms.txt](https://raw.githubusercontent.com/langchain-ai/langgraph/main/docs/llms.txt), [LangChain llms.txt](https://docs.langchain.com/llms.txt)
- MLflow tracing, evaluation, and integrations. [MLflow llms.txt](https://mlflow.org/llms.txt)
