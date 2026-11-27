# Phase 1 Gateway qualification

`ChatAnthropic` 1.7.12 with `anthropic` 2.13.0 is blocked for the benchmark. Its Anthropic SDK retries reuse the original OAuth bearer. Streaming can also lose input and cache usage when the terminal event carries only output usage. Use the existing Anthropic Messages client and loop for the next batch and defer Phase 2, following [the Phase 1 fallback](../../docs/plans/langgraph.md#phase-1--qualify-a-maintained-model-integration).

## Reproduce

Run from the repository root. These probes were ported from the prior Gateway worktree at `6f86c9d871eb40a1343a816f6ecbef03c187eada` and run against `f0d2d5b324298c8ddb67e55de8987991f5898c57`, with baseline `uv.lock` Git blob `1d8dad1d7c2c3a10714145e93881d03dadc673bd`. The isolated probe environment used CPython 3.13.0 on macOS arm64 and the exact versions in [requirements.txt](requirements.txt). The wire path uses `httpx2` 2.16.2, `databricks-sdk` 0.170.0, and `langchain-core` 1.8.4.

```sh
mkdir -p .cache
export UV_CACHE_DIR="$PWD/.cache/gateway-uv"
uv venv --python 3.13 .cache/gateway-probe-venv
uv pip sync --python .cache/gateway-probe-venv/bin/python qualification/gateway/requirements.txt
TMPDIR="$PWD/.cache" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  .cache/gateway-probe-venv/bin/python -m pytest -v \
  --basetemp .cache/gateway-probe-tests qualification/gateway/test_chat_anthropic.py

uv sync --frozen
TMPDIR="$PWD/.cache" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  .venv/bin/python -m pytest -q --basetemp .cache/gateway-baseline-tests \
  tests/pharma_eval/test_llm_gateway*.py tests/pharma_eval/test_grader.py
```

The probe suite passed **33 cases**, including assertions that reproduce the compatibility gaps. The frozen Gateway and grader baseline passed **70 cases**. The candidate suite blocks socket connections, uses synthetic credentials and an offline Databricks CLI shim, and captures HTTP after SDK request assembly. Dependency installation can access PyPI.

## Offline wire results

| Check | Observed result |
| --- | --- |
| OAuth and request tags | The SDK profile supplied bearer A. A simulated HTTP 429 advanced the fixture clock past expiry. The profile supplied bearer B before the SDK retry. The captured retry sent A and got HTTP 401. A fresh invocation with B succeeded. Both SDK attempts sent identical bodies. The supplied `Databricks-Ai-Gateway-Request-Tags` header survived every attempt and no API-key header was sent. |
| Supported transport configuration | `ChatAnthropic` builds its own HTTP clients using its base URL, timeout, and proxy settings. `http_client`, `http_async_client`, `client`, `auth_token`, `credentials`, and `middleware` flowed into Messages arguments and failed before HTTP. Static `default_headers` and `extra_headers` are usable for tags and fixed bearers. This version lacks a public model setting for per-attempt signing or final-wire inspection. |
| Signed replay | JSON and SSE each preserved two tool-use rounds over three requests. System and ordered tool definitions stayed identical. The previous `messages` array was an exact prefix on replay. Summarized thinking, signed empty thinking, and opaque redacted thinking survived in order. Tool results remained in one user message per round with matching IDs and ordering. Effort `high`, the 1,024-token limit, and top-level ephemeral cache control serialized correctly. |
| Usage | JSON and SSE with all counts in the terminal `message_delta` mapped raw input `10`, cache read `4`, cache creation `2`, and output `3` to total input `16` and output `3`. With only output usage in `message_delta`, `ChatAnthropic` returned input `0`, output `3`, and no cache details despite complete input/cache counts in `message_start`. The direct Anthropic SDK produced the original four counts from the same split fixture. |
| Errors and stops | HTTP `408`, `409`, `429`, and `503` made three attempts with a two-retry budget and surfaced the final status. HTTP `400`, `401`, `403`, `404`, and `413` stopped after one attempt. Connection errors and read timeouts exhausted a one-retry budget and surfaced as `AnthropicConnectionError` and `AnthropicTimeoutError`. JSON and SSE surfaced `tool_use`, `end_turn`, `max_tokens`, and `refusal` in response metadata. |
| Native schema | `with_structured_output(..., method="json_schema")` rejected the benchmark dictionary before HTTP until given the title `BenchmarkGrade`. With the title supplied in the probe, JSON and SSE requests had `output_config.format.type=json_schema` and omitted `tool_choice` and `tools`. The SDK normalized the string enum by dropping its redundant `type: string`. The fixture grade parsed correctly. An invalid dictionary response also parsed, so client-side validation of the complete grade remains a separate requirement. |
| Strict thinking controls | The request included the `thinking-binding-controls-2026-08-01` beta header and `thinking.block_binding.prefix_mismatch_behavior="error"`. The offline fixture proves serialization. Gateway enforcement, a server-side negative control, returned `input_transformations`, and actual prompt-cache hits require live evidence. |

[ChatAnthropic reference](https://reference.langchain.com/python/langchain-anthropic/chat_models/ChatAnthropic) · [Azure Databricks Messages API](https://learn.microsoft.com/en-us/azure/databricks/machine-learning/model-serving/query-anthropic-messages) · [Anthropic streaming event format](https://platform.claude.com/docs/en/build-with-claude/streaming)

## Alternatives

- `RunnableLambda(...).with_retry()` refreshed the profile bearer for a second `invoke()` attempt with SDK retries disabled. Both JSON and SSE invocations sent the same Messages body and tags on both attempts. The outer retry uses its own backoff and lacks a public option for HTTP `Retry-After`. The `stream()` and `transform()` methods bypass that retry policy. Split-usage recovery, LangGraph integration, and final-wire inspection remain unresolved. [LangChain retry API](https://reference.langchain.com/python/langchain-core/runnables/base/Runnable/with_retry) · [Runnable retry implementation](https://github.com/langchain-ai/langchain/blob/master/libs/core/langchain_core/runnables/retry.py)
- The maintained `anthropic` SDK on its native Messages API is the tested fallback through the existing benchmark client. The baseline suite verifies per-attempt auth via the supported `httpx2` client configuration, Gateway-tagged requests, and redacted dry-run preview without sign-in. The split-usage probe also verifies its native SSE assembly. This keeps current benchmark behavior while the framework migration is deferred. [Existing Gateway client](../../src/pharma_eval/agent/llm.py) · [Baseline Gateway tests](../../tests/pharma_eval/test_llm_gateway.py) · [Anthropic Python SDK](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/python)
- `ChatDatabricks` delegates to Chat Completions or Open Responses. Those request formats cannot verify the same signed Messages history. Azure Databricks also documents a 400 for the Chat Completions `response_format` on Opus 5.5. Evaluating Open Responses would require separate model and grader parity qualification. [Databricks integration source](https://github.com/databricks/databricks-ai-bridge/blob/main/integrations/langchain/src/databricks_langchain/chat_models.py) · [Azure Databricks Messages API](https://learn.microsoft.com/en-us/azure/databricks/machine-learning/model-serving/query-anthropic-messages)

## Upstream follow-up

- **Per-attempt HTTP authentication and inspection.** The maintained integration
  must expose a supported HTTP client or hook for auth or inspection in both sync
  and async paths, on every actual HTTP attempt including SDK retries. An offline
  expiry test must show the refreshed Databricks bearer, retained request tags,
  and unchanged signed Messages body on the retry. [Stale bearer repro](test_chat_anthropic.py#L57)
- **SSE usage assembly.** Preserve input tokens and both cache counters from
  `message_start` when `message_delta` reports only output tokens. The fixture must
  yield 10 uncached input tokens, 4 cache-read input tokens, 2 cache-creation input
  tokens, and 3 output tokens, with 16 total input tokens and no double-counting.
  [Split usage repro](test_chat_anthropic.py#L263)

Keep live runs on hold until a maintained candidate passes OAuth, retry, usage,
native schema, and wire replay checks offline. Then request approval for one
bounded live run with a request and token budget and a cost estimate. Cover
endpoint availability, strict signed replay and its changed-prefix negative
control, a native structured grade, and a cache hit on a repeated prefix. Treat
Open Responses as a separate parity evaluation if pursued.
