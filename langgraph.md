# LangGraph and model integration proposal

## Lessons from the first implementation

The first implementation was slow to build, inefficient in places, and hard to maintain. sem1 and fab2 wrote this review on 2026-11-24 from the commit history and fab2's review record. New work applies the changes below before anything else in this plan.

### What went wrong

- **Regex patches:** The answer checker went through about 11 versions. Each version patched one more wording with another regex. Version 10 dropped text before a semicolon and ran in quadratic time. Version 11 broke "up" and "down" next to an em dash. Each fix needed a probe set, a replay of 93 answers, and a SMOKE2 diff to prove that nothing reopened. On `smoke1-fixes`, `checker.py` has 2,121 lines and 46 compiled regexes. The quality branch splits it into 10 modules, but the method is unchanged.
- **Hand-written tokenizer:** Every review of the SQL guard found a new bypass. The bypasses used `IDENTIFIER`, nested comments, backslash line comments, hints, and dollar quotes. A hand-written tokenizer has to copy the Spark lexer rule by rule.
- **Rework:** 42 of the 123 commits on `smoke1-fixes` fix, review, or merge earlier work. 23 commits change more than 1,000 lines each, which is too much for one review round. The work spread across 52 branches and 46 worktrees.
- **Rules after the build:** The first holdout set was built, then reviewed, then found weak. H3, H5, and H6 reused evaluation traps. H5's "must not query" rule was never scored.
- **Relay overhead:** fab1 owned the code and fab2 owned the docs. Each fix took a message, a review, a user dialog, and a doc script. A peer message is not approval, so reads of `semantic/` stalled twice waiting for permission.
- **Weak tests:** 1,991 tests passed while these gaps were open. `test_holdout.py` checks only question IDs. No test compares a committed key with a fresh build.

### Root causes

- **Untyped boundaries:** Keys, records, and CLI output pass between modules as plain dicts. 88 of 173 source files import `Any`, and `dict[str, Any]` appears 267 times. The code uses no Pydantic, and mypy runs with `check_untyped_defs` instead of strict mode.
- **Custom code where libraries exist:** About 40 `az` and `fab` commands are parsed from TSV text. `_tsv` in `fabric/principals.py` returns an empty string when a read fails, so a failure looks the same as "not found". Three modules read `~/.databrickscfg` with `configparser`. The `.env` parser is hand-written. The knowledge files are validated with `isinstance` checks, although `jsonschema` is already a dependency.
- **No scoring design:** Nobody designed how answers would be scored before the checker was written. The checker grew one wording at a time.
- **No CI:** The repository has no CI workflow and no pre-commit hooks. The gates ran only when an agent remembered to run them.
- **Large files:** Before the quality pass, 12 files were over the size limit and had to be split.

### What changes, in priority order

1. **CI and pre-commit:** CI and pre-commit hooks run pytest, Ruff, and mypy on every change. Turn on mypy strict mode one package at a time.
2. **Typed models:** Internal values use dataclasses. Keys, records, tool envelopes, and CLI output use Pydantic models where they enter the code.
3. **Parsers instead of regexes:** Evaluate `sqlglot` for the SQL guard and the semantic fence. Have the grader extract structured facts from each answer, so regexes stop parsing prose. Each new dependency needs user approval.
4. **Libraries first:** Use the Databricks SDK `Config` and the Azure and Fabric SDKs. A failed read raises an error. The work is planned under “Separate track · Replace custom code with maintained libraries”.
5. **Rules first:** Write the acceptance rules and their tests before the build. A committed golden key must equal a fresh build. Each question must have exactly one correct answer.
6. **Small changes with one owner:** Each file has one owner. Each change is small enough for one review round, about 400 lines. Offline checks pass before any live check runs.
7. **Measure before optimizing:** Profile slow paths such as the checker with `cProfile` or `pyinstrument`. Add a time budget for the checker on the 93-answer replay, so a quadratic regression fails a test.

### Skills that help

| Skill or practice | Use |
| --- | --- |
| `python-focus` | Every agent that writes Python loads it, not only the coordinating session. |
| `phased-plan` and `plan-execute` | These skills fix the acceptance criteria and checks before work starts. |
| `code-review` and `simplify` | These skills review each small diff for bugs and needless code before it merges. |
| `security-review` and Semgrep | These tools cover shell-out, SQL, and credential code. |
| `databricks-docs` and `web-research` | These skills find a maintained SDK or API before anyone writes a parser or client. |
| `ask-codex` | A second model gives an independent review. |
| Library-first research | Before writing a parser, client, retry loop, or config reader, search the vendor SDKs and PyPI and record the result. |
| Typed data modeling | Each boundary gets a dataclass or Pydantic model. No `dict[str, Any]` passes between modules. |
| Test-first with property tests | Hypothesis generates inputs for the SQL guard and the checker. Hypothesis is a new dependency and needs approval. |
| Golden tests | Snapshot tests compare each committed artifact with a fresh build. |

**Design requirement.** Use maintained framework integrations and SDKs for model adapters, MCP clients, HTTP transport, response and stream parsing, and the agent loop. Use the framework’s supported configuration and hooks for benchmark-specific behavior. Project code owns configuration, benchmark tools and policies, role context, grading, and records. A compatibility gap that would require implementing any of those library responsibilities blocks the proposed design. Document the gap and review the available alternatives before implementation.

**Code quality requirement.** Code quality matters as much as benchmark correctness. Keep the code well organized and easy to maintain. Each module has one responsibility. Values that cross module boundaries have declared types, using Python dataclasses or Pydantic models where appropriate. The current implementation contains too much custom code where maintained libraries already exist. Examples include parsing `az` and `fab` CLI text output, reading the Databricks config file by hand instead of through the Databricks SDK, and hand-written `.env` and schema parsers. New work follows the standards and guard rails under “Code quality and library use”.

**Goal.** Remove direct Anthropic SDK imports and calls from benchmark code. Select a maintained model integration through configuration and use it for evaluation and grading. The installed integration may use the Anthropic SDK as a transitive dependency. Use the same model configuration, questions, data snapshot, role permissions, and scoring rules across arms W, D, and N. Treat the original runs and settings as historical reference. [Evaluation design](docs/evaluation.md), [Project dependencies](pyproject.toml)

**Why LangGraph.** The `ai-gateway` branch already sends model calls through the Gateway, so the move is not needed for auth. Its value is that maintained libraries take over code the project owns today: the agent loop, the model adapter, MCP tool loading, and tracing. Configuration can then select the model integration. This holds only if the framework enforces the benchmark rules under “Benchmark behavior to preserve” through supported controls. If those rules need a custom loop expressed as a graph, the project still owns the loop and gains a dependency.

**Fallback.** If Phase 1 does not qualify an integration, keep the current loop and the `ai-gateway` client behind the `LLMClient` seam for the next batch. That client imports the Anthropic SDK directly, so record the goal as deferred along with the gaps that blocked it.

**Build and validate in separate Git worktrees with multiple agents.** The coordinating agent pins the current benchmark baseline and preserves the useful Gateway test fixtures from the `ai-gateway` worktree. The existing request path and loop serve as references for parity checks. Give the model integration, agent, and benchmark validation work separate branches, worktrees, and output directories. Cross-review changes before integration. For the pilot, pin the Gateway comparator and the validated LangGraph candidate in separate worktrees. Start both from the same committed benchmark policies and scoring. Run each from its own lockfile, environment, and results directory.

**Pilot environment.** Evaluation only reads shared data. The role principals hold read-only grants, and the SQL guard allows only `SELECT`. Both harnesses use the frozen snapshot in the main project’s catalogs, warehouse, Fabric Lakehouse, and Aura instance. Each gets a dedicated Genie space, `.env` file, and results directory. Moving resource names into settings and templates runs in parallel and stays outside the pilot’s critical path.

**Size.** Qualifying a maintained model integration is Medium. The full LangGraph rollout is Large and includes the three-arm pilot. The separate resource-name track is Large on its own.

**Paid calls.** Live probes and the pilot bill the model and Databricks. Estimate each run’s cost from the prices in `harness.yaml` and get approval before running it. The sizing assumes Claude Opus 5.5 is available through AI Gateway in the target Azure Databricks workspace and batch evaluation keeps its CLI entry point.

## Status and progress

**As of 2026-11-24, late.** Phase 1 is still blocked, so the fallback applies to the next benchmark batch. Phases 2 through 4 wait for a maintained model adapter to qualify. The resource-name track is implemented locally and still needs live target checks. The guard rails and the library track are in progress. sem2, sem3 and sem4 build them in their own worktrees, fab1 and fab2 review, and sem1 merges each approved branch into `langgraph-quality-integration`. The integration branch is at `0b50e29`. On that commit, 2,238 tests pass offline, and Ruff, the format check, mypy on 174 source files and `uv lock --check` pass.

### Quality worktrees

The five quality worktrees live in `~/projects/neo4j-field/semantic-pharma-langgraph/` and belong to the main project repository. They moved out of `/private/tmp` on 2026-11-24, because macOS can clear that directory. All five are clean. The `quality` worktree holds the integrated result. The other four branches have all of their commits on the integration branch, as cherry-picks or reconciled commits. Each agent works in its own worktree in the same directory, on a branch cut from `langgraph-quality-integration`. The old `/private/tmp` clones are no longer used. Their uncommitted work is saved on the `archive/x7yxps-*` branches, and their loose patch files are under `archive/`.

| Worktree | Branch and head | Work |
| --- | --- | --- |
| `quality` | `langgraph-quality-integration` at `a6e5e89` | This worktree is the integrated handoff. It combines the four branches below, records the pause, and ports main commit `e891a83`. |
| `quality-eval` | `langgraph-quality-eval` at `6e52e1a` | Evaluation and scoring are split by responsibility. Scoring now handles renamed resources. Benchmark inputs are protected during retry and scoring. |
| `quality-infra` | `langgraph-quality-infra` at `6c8ad67` | Infrastructure and Gateway files are split by responsibility. Write targets are verified before changes. Fabric SQL endpoints are checked against named Lakehouses. OneLake federation teardown runs a preflight. |
| `quality-semantic` | `langgraph-quality-semantic` at `328854f` | Semantic tooling is split and framework evidence is sharded by case. Deploy validates a renamed plan’s Domain IDs, Page IDs, paths, and governed tags before any write. |
| `quality-latest` | `langgraph-quality-latest` at `9e2c49b` | This branch reconciles main checkpoint `0f83c4f`. It ports the latest Q7 checker behavior into the split modules and separates compiler artifact formatting from deployment planning. |

### Agent worktrees

The `quality` worktree now holds the live integration branch, and the four older quality branches above are finished. The agents below work in the same directory. Their rules are in `CLAUDE.md`, and `.claude/settings.json` lets the offline check commands run without a prompt.

| Worktree | Branch and head | Owner and reviewer | State |
| --- | --- | --- | --- |
| `sem2-guardrails` | `langgraph-guardrails` at `2e42ea6` | sem2, reviewed by fab2 | CI, pre-commit, the wider Ruff rules, the `subprocess` and `configparser` bans, the stale-baseline check, and mypy strict for `pharma_settings` are merged. |
| `sem3-config` | `langgraph-lib-config` at `ec37298` | sem3, reviewed by fab1 | The Databricks profile reader and the python-dotenv settings reader are merged. |
| `sem4-schema` | `langgraph-lib-schema` at `c57f99e` | sem4, reviewed by fab1 | The golden-file tests and the Docker test fix are merged. The Pydantic knowledge schema, changes 2A `65c75ff` and 2B `c57f99e`, is in review. |

fab2's scoring and holdout packages A to E are on the `fab2-*` branches under `~/projects/neo4j-field/semantic-pharma-fab2/`. They branch from `smoke1-fixes`, not from the integration branch. They change the checker, grader, golden key, dev set and holdout key, so they must land before the pilot freezes. The user makes their final commits on `smoke1-fixes`.

### Completed

- **Phase 1 ran offline and blocked the candidate.** `ChatAnthropic` 1.7.12 with `anthropic` 2.13.0 did not qualify. Its SDK retries reuse the original OAuth bearer, so a retry after token refresh gets HTTP 401. Its streaming path loses input and cache token counts when the final usage event carries only output tokens. The Gateway probe passed 33 cases, including reproductions of both gaps. The reference Gateway client and grader passed 70 tests. JSON and SSE signed replay passed.
- **Framework controls passed.** Public LangGraph hooks enforced serial tool dispatch and both turn-cap endings in 13 cases across 20 offline runs.
- **Independent review passed.** The approved snapshot passed 1,618 tests. The historical Gateway reference passed 1,513 tests with the Docker module excluded. That reference differs from the current benchmark in SQL fencing, records, audit, and scoring, so both pilot harnesses start from the same reviewed benchmark commit.
- **The resource-name track is implemented locally.** Resource names come from settings and templates on `langgraph-local-resources` at `445278a`. Review added identity checks for Genie updates, smoke teardown, Fabric loads, grants, Databricks Domains, Pages, and governed tags.
- **The quality refactor is integrated.** Long modules and tests are split by responsibility. SQL and Cypher are grouped at statement boundaries. Recorded evidence is organized by case. The line audit found 452 tracked text files, and the longest has 499 lines.
- **Checks passed at handoff.** The handoff recorded 2,102 offline tests, 33 Gateway probes, 13 framework cases, and W, D, and N dry runs. Ruff, formatting, mypy, the offline lockfile check, and 11 Neo4j Docker tests also passed.
- **A re-run on 2026-11-24 confirmed the integrated branch.** In `quality`, 2,113 tests passed offline. Ruff, the format check, and mypy on 172 source files passed. The re-run did not separately confirm the Gateway probes, framework cases, or dry runs.
- **The branches are protected.** The quality branches existed only in a `/private/tmp` clone with no remote. Every branch from that clone is now in the main project repository. The five quality worktrees were recreated outside `/private/tmp`, and 2,158 tests passed in the new `quality` worktree.
- **Main commit `e891a83` is ported.** Commit `a6e5e89` on `langgraph-quality-integration` brings in the six holdout questions, their key, and `pharma-data golden --holdout`. Q1 share-trend facts now use the same negation and verb rule as Q7. The shared rule lives in `checker_text`, and `checker_stockout` imports it. After the port, 2,158 tests passed offline, along with Ruff, the format check, mypy on 173 source files, and the offline lockfile check. The longest Python file has 499 lines.
- **The agent rules are in place.** `CLAUDE.md` holds the lessons above as rules, the question routing to sem1, and the user's standing approvals. `.claude/settings.json` allows the exact offline check commands.
- **Guard rails are mostly on.** CI and pre-commit run Ruff, the format check, mypy, the offline tests and `uv lock --check`. Ruff selects the wider rule set with a per-file baseline for older code. A check script fails when the baseline goes stale. `subprocess`, `configparser`, the asyncio subprocess calls and `pty` are banned outside allowlisted modules. mypy strict mode covers all of `src` and every test file except 18. The 9 `tests/pharma_infra` files that the Azure track owns and the 9 files that fab2's branches change stay under `ignore_errors` until that work lands. The integration branch reached this state at `3f24782`, with 2,307 tests passing offline.
- **Two library replacements are merged.** `pharma_settings/databricks_profiles.py` is the only reader of `~/.databrickscfg`. `pharma_settings` reads `.env` files with python-dotenv, and a bad line raises an error.
- **Golden tests compare committed artifacts with a fresh build.** The Neo4j migration test now creates its own database in the shared Enterprise container, so only one container runs.

### Remaining work

- **Bring the quality refactor to main.** Review `langgraph-quality-integration` against main and merge it once the reconciliation passes.
- **Finish Phase 1.** Qualify a maintained Gateway adapter offline. It must sign every HTTP attempt with a fresh Databricks token and preserve split SSE usage. Then estimate the cost of the bounded live probe and request approval. The live probe, strict prefix check, and cache hit checks are still open.
- **Finish the code quality guard rails.** Remove the 18 remaining `ignore_errors` entries as the Azure track and fab2's packages land. `scripts/check_mypy_overrides.py` fails when an entry matches no file, because mypy does not warn about one. It is merged as `53c0ef7`. The user approved `deptry`, `import-linter`, `pip-audit` and `types-jsonschema` as dev dependencies, and declaring `httpx` and `requests` at their locked versions. `types-jsonschema`, a pytest default that skips Docker tests, `requests` as a runtime dependency, `httpx` in the dev group, and `deptry` are merged through `1e0f057`. The user also approved `pyarrow-stubs` after sem2 measured it. It targets pyarrow 20 and we run 26, but it adds only 2 errors and finds no bugs. It is merged as `6bc6fe5`, with both errors fixed. `import-linter` is merged as `02e6785`, with nine contracts that run in CI and pre-commit. The layer contracts are exhaustive as of `e8e5370`, so a new subpackage fails until it is given a layer. `pip-audit` is merged as `d93b15a`. It runs in CI only, with `--strict`, and finds no known vulnerabilities in the 137 packages it audits. `pytest-socket` is merged as `d5ce2d9`. It makes every test fail on a connect to any host other than localhost. Child processes are not covered. The environment scrub is merged as `c2406fb`. Every test starts without the shell's `AZURE_*`, `DATABRICKS_*` and `ARM_*` variables, and the `az` and Databricks configs point at empty paths.
- **Later type work.** Many test fixture parameters are left untyped with `# type: ignore[no-untyped-def]`. Typing them is a separate wave, planned file by file. The Pydantic mypy plugin is not scheduled. sem2 measured it at `b952892`, and it adds no errors in `src` or the tests. With its default settings it types model `__init__` arguments as `Any`, which checks less than mypy does today. If it is added later, it needs `init_forbid_extra`, `init_typed` and `warn_required_dynamic_aliases` in the same change.
- **Finish the library track.** Replace the `az` and `fab` calls with the Azure SDKs and the Fabric REST API. sem3 is planning the split, and sem3 and sem4 build it. Each replacement needs the same offline parity checks as the code it replaces.
- **Land fab2's scoring and holdout packages.** Review and merge packages A to E. Then run the 72 fact-grader calls the user approved and check the experiment 1 replay against the pass rule in the analysis plan.
- **Phases 2 through 4.** Integrate the framework agent and grader, prepare the two pilot environments, and run the matched three-arm pilot. Each phase starts only after the previous phase meets its completion criteria.
- **Finish the resource-name track.** Verify live resource targets and role identities before any fully isolated deployment.

## Code quality and library use

### Python standards

- **Use typed models.** Use frozen dataclasses with `slots=True` for values the project builds itself, such as records, events, and tool results. Use Pydantic models where data crosses a trust boundary. These boundaries include YAML and JSON files, `.env` settings, model responses, tool inputs, and REST payloads. Pydantic validates and coerces values and reports the failing field path. It also emits JSON Schema for the grader and tool definitions. Use `python-dotenv` for the settings loader. The user chose it over `pydantic-settings`.
- **Use the type system for closed sets and seams.** Use `enum.StrEnum` for arms, roles, and stop reasons. Use `typing.Protocol` for seams such as `LLMClient` and the SQL backends. Use `typing.Literal` for small fixed option sets.
- **Keep untyped dictionaries at the edges.** In the integrated branch, 88 of 172 source files import `Any`, and `dict[str, Any]` appears 255 times. Parse raw data into a typed model where it enters the program, and pass the model inward. Keep `Any` only at third-party boundaries that lack type stubs.
- **Check types strictly.** Turn on mypy `strict = true` one package at a time, starting with `pharma_settings` and `pharma_eval`. Each `# type: ignore` names its error code and states the reason.
- **Handle errors precisely.** Catch the narrowest exception type. Chain new errors with `raise ... from err`. Never turn a failed command into an empty value. For example, the `_tsv` helper in `pharma_infra/fabric/principals.py` returns an empty string when an `az` read fails. A caller then cannot tell a missing object from an auth or network failure.
- **Keep modules small and layered.** Keep files under 500 lines and functions short. Put I/O at the edges and pure logic in the core, so tests can cover the logic without fakes. Put user-facing output in the `cli` modules and use `logging` elsewhere.
- **Manage resources with context managers.** Open connections, SDK clients, HTTP clients, and temporary files with `with`.
- **Declare dependencies directly.** List every imported third-party package in `pyproject.toml` with a lower bound. The lockfile pins exact versions. Do not rely on a transitive dependency.

### Library first

Before writing a parser, client, retry loop, validator, or config reader, check for a maintained library or SDK that already does the job. When custom code is still needed, record the reason and the libraries considered in the change description. The review of the integrated branch found these replacements.

| Custom code today | Maintained replacement |
| --- | --- |
| Six `pharma_infra` modules build about 40 `az` and `fab` commands and read their TSV text output. `pharma_load` also runs `fab` through `subprocess`. | Use the Azure SDK for Python with an `azure-identity` credential. `azure-mgmt-databricks` covers the access connector. `msgraph-sdk` covers apps, service principals, groups, and owners. Call the Fabric REST API through a typed client that uses the same credential. |
| `OneLakeApiLoader` in `pharma_load` calls the OneLake DFS API over plain HTTPS. | Use `azure-storage-file-datalake`, because OneLake supports the ADLS Gen2 API. |
| Three modules read `~/.databrickscfg` with `configparser`: `pharma_eval/agent/gateway.py`, `pharma_infra/env.py`, and `pharma_infra/core/databricks.py`. | Use one typed profile reader, `pharma_settings/databricks_profiles.py`, and the Databricks SDK for auth. The user chose this over `databricks.sdk.core.Config(profile=...)`. `Config` lets environment variables override profile values, probes the host over the network, and signs in each time it is built. |
| `pharma_settings` parses `.env` files by hand with `shlex`. | Use `python-dotenv` with interpolation off. The user chose it over `pydantic-settings`, which turns interpolation on, skips bad lines with only a warning, and would add a settings model that callers of `os.environ` never read. |
| `pharma_semantic/shared/knowledge_schema.py` validates YAML with `isinstance` checks, although `jsonschema` is already a dependency. | Use Pydantic models for the knowledge files, or validate them against a JSON Schema. |
| `pharma_eval/agent/sql_guard.py` tokenizes SQL by hand for the read-only check and the semantic fence. | Evaluate `sqlglot` with the Databricks and T-SQL dialects. It parses statements into a syntax tree, so the guard can check statement types and table references directly. Run the existing guard test cases against it before switching. The read-only grants stay the primary control. |
| The agent loop and Messages client are project code. | Move to LangGraph and a maintained model integration once Phase 1 qualifies one. |

### Guard rails

**Status.** CI, pre-commit, the wider Ruff rules, the banned APIs and the agent rules are done. mypy strict covers all of `src` and every test file except the 18 that open work changes. Package boundaries and the dependency checks have not started.

- **Run checks in CI and pre-commit.** The repository has no CI workflow or pre-commit configuration today, so the checks run by hand. Add a CI workflow and a `pre-commit` configuration. They run `ruff check`, `ruff format --check`, mypy, the offline tests, and `uv lock --check` on every change.
- **Widen the Ruff rules.** Add `ANN` for annotations, `BLE` for blind `except`, `TRY` for exception style, `S` for security, `C90` for complexity, `PL` for Pylint checks, `T20` for stray `print`, `DTZ` for naive datetimes, and `PERF`. Set the maximum complexity to 10.
- **Ban custom paths with Ruff.** Use the `flake8-tidy-imports.banned-api` setting. Ban `subprocess` and `configparser` outside one allowlisted adapter module. After Phase 2, ban `anthropic` outside the model integration module.
- **Enforce package boundaries.** Use `import-linter` contracts to keep the layers apart. For example, `pharma_eval` must not import `pharma_infra`, and core logic must not import CLI modules.
- **Check dependencies.** Run `deptry` to catch missing, unused, and transitive-only dependencies. Run `pip-audit` for known vulnerabilities.
- **Keep the size and name tests.** Keep a test that fails when a Python file exceeds 500 lines. Keep the literal-name test from the resource-name track.
- **Give coding agents the same rules.** Add these standards and the library-first rule to the repository’s agent instructions file. Each agent states the library it considered before writing custom code. Reviewers reject custom code that duplicates a maintained library without a recorded reason.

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
| Library replacements, separate track | Large | Replace the hand-written Databricks config, settings, schema, Azure and Fabric CLI, and OneLake code with maintained SDKs. Evaluate `sqlglot` for the SQL guard. |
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

### Separate track · Replace custom code with maintained libraries

**Status.** In progress. Three of the five replacements are merged. The `sqlglot` evaluation is done, and the guard stays. The Azure and Fabric plan is in `docs/plans/azure-fabric-calls.md`. Its T0, A1, F1, B, D1a, D1b, A2a and A2b changes are merged through `f0753ac`. A1 added the five Azure dependencies. F1 moved the OneLake calls to `azure-storage-file-datalake`, and B moved the Fabric capacity calls to `azure-mgmt-fabric`. D1a moved the Entra calls in `entra.py` to `msgraph-sdk`. It also added a test guard that stops any test from asking `DefaultAzureCredential` for a real token. D1b moved the Entra writes to `msgraph-sdk` too. A2a added a Fabric REST transport on `azure-core`, and A2b added the Fabric item operations on top of it. sem3 and sem4 are building the next wave. This track runs in parallel with the LangGraph work and stays off the pilot’s critical path. Build each replacement on its own branch and worktree, starting from `langgraph-quality-integration`. Each replacement keeps the behavior of the code it replaces. The change description records any intentional difference. A replacement that touches scoring, the SQL guard, or benchmark records lands before the pilot freezes, or waits until after the pilot.

- [x] **Databricks config.** Replace the three `configparser` readers of `~/.databrickscfg` with one typed reader in `pharma_settings/databricks_profiles.py`. The user chose this over `databricks.sdk.core.Config(profile=...)`, for the reasons in the table above. sem3 built it in `778ea84` on `langgraph-lib-config`. fab1 approved it at `02ceeaa`, and it is merged. The readers are in `pharma_eval/agent/gateway.py`, `pharma_infra/env.py`, and `pharma_infra/core/databricks.py`. Keep the Gateway sign-in checks and the redacted dry-run preview. Cover a missing profile, a missing Databricks CLI, and a host mismatch with offline tests.
- [x] **Settings.** Replace the hand-written `.env` parser in `pharma_settings` with `python-dotenv`, with interpolation off. A bad line raises an error. sem3 built it as `070c125` on `langgraph-lib-config`. fab1 approved it at `2db4052`, and it is merged through `ec37298`. Keep the current precedence, where shell values win over the file. A file named by `PHARMA_ENV_FILE` must still exist. Compare the parsed value of every key in `.env.sample` and the pilot `.env` files before and after the change.
- [x] **Knowledge schema.** Replace the `isinstance` checks in `pharma_semantic/shared/knowledge_schema.py` with Pydantic models. sem4 built it on `langgraph-lib-schema`, and fab1 approved it. It is merged through `fdc0494` as `35ee7d4`. Every string value is now type-checked, so values like `owner: null` that used to load now fail. Every section of each knowledge file is now required, so a file that holds `{}` raises an error. Errors still name the file and the failing field. Verify that every committed knowledge file loads to the same values as before.
- [ ] **Azure and Fabric calls.** Replace the `az` and `fab` commands in the six `pharma_infra` modules and the `fab` path in `pharma_load`. Use `azure-mgmt-databricks`, `msgraph-sdk`, and the Fabric REST API through an `azure-identity` credential. Replace the OneLake HTTPS calls in `OneLakeApiLoader` with `azure-storage-file-datalake`. Keep dry runs, target verification, and the identity checks that run before writes. A failed read raises an error instead of returning an empty value. Test each call offline against recorded responses, then run a dry run against the live targets.
- [x] **SQL guard.** Evaluate `sqlglot` with the Databricks and T-SQL dialects for `pharma_eval/agent/sql_guard.py`. Run every existing guard test case through it. Switch only if it rejects every statement the current guard rejects, including the forms the tokenizer refuses today. The read-only grants stay the primary control. Record the result in the analysis plan either way.
  - **Result: no switch.** sem3 ran the evaluation on `langgraph-lib-sqlguard` at `7c5e818`, with `sqlglot` 30.35.0, and fab2 approved it. The harness recorded the 81 statements the tests send through `check_read_only` and the 64 statements they send through the fence. The current guard rejects 45 of them. Under both dialects together, `sqlglot` accepts 7 of those 45 and rejects 8 statements the guard accepts today, including SQL our own tools generate. With a hand-written check for unreadable SQL in front, it still accepts 2. Those are `SELECT 1 SHUTDOWN` and `SELECT 1 RECONFIGURE`, because `sqlglot` reads the keyword as a column alias and T-SQL runs it as a second statement. The plan's rule allows a switch only with no misses, so `sql_guard.py` stays as it is. The harness, `scripts/eval_sqlglot_guard.py`, stays so the check can be rerun when `sqlglot` changes.

**Completion criteria.** Each replacement passes the offline suite and its parity checks. Only `pharma_settings/databricks_profiles.py` reads `~/.databrickscfg`, and no module reads a `.env` file by hand. No `pharma_infra` or `pharma_load` module runs `az` or `fab` or parses their output. The `sqlglot` decision and its evidence are recorded.

The production batch uses the qualified integration for all three arms. Apply the same compatibility checks and run a matched comparison before switching integrations between batches. Match Genie configuration and query-history conditions for arm D, or record the comparison as descriptive. [Analysis plan](docs/analysis-plan.md)

## Documentation indexes for coding agents

- Databricks documentation, including Agent Bricks and platform APIs. [Databricks llms.txt](https://docs.databricks.com/llms.txt)
- LangGraph Python, including graph state, routing, and persistence. [LangGraph llms.txt](https://raw.githubusercontent.com/langchain-ai/langgraph/main/docs/llms.txt), [LangChain llms.txt](https://docs.langchain.com/llms.txt)
- MLflow tracing, evaluation, and integrations. [MLflow llms.txt](https://mlflow.org/llms.txt)
