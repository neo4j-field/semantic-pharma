# Phase 1 framework qualification

The scripted framework check passes on baseline `f0d2d5b` with Python 3.13.0
on macOS arm64, LangChain 1.5.2, LangChain Core 1.8.4, LangGraph 1.2.24, and
LangGraph Prebuilt 1.1.3. `create_agent` owns model and tool iteration, state
updates, dispatch and correlation. The probe uses a local `BaseChatModel`
fixture, real C3 tool envelopes, and public middleware and callback APIs.
[Probe](qualify.py) · [Recorded evidence](evidence.json) · [Benchmark requirements](../../docs/plans/langgraph.md#benchmark-behavior-to-preserve)

## Reproduce offline

From the worktree root, use a locally installed Python 3.13 and a prepopulated
wheelhouse containing wheels for the versions in [requirements.txt](requirements.txt).
The commands default to the wheelhouse in this worktree's ignored cache. Set
`FRAMEWORK_WHEELHOUSE` to use another local directory. This run recovered wheels
from the local uv cache using their embedded `WHEEL` tags where the prior
wheelhouse filenames contained uv's cache keys.

```sh
probe=qualification/framework
uv --offline --cache-dir "$probe/.cache" venv --python 3.13 "$probe/.venv"
uv --offline --cache-dir "$probe/.cache" pip sync --no-index \
  --find-links "${FRAMEWORK_WHEELHOUSE:-$probe/.cache/wheelhouse}" \
  --python "$probe/.venv/bin/python" "$probe/requirements.txt"
PYTHONPATH=src LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false \
  "$probe/.venv/bin/python" "$probe/qualify.py" --output "$probe/.cache/reproduced.json"
```

The command prints 13 `PASS` lines and exits nonzero on a failed assertion or
unexpected exception. The JSON output is an index with paths relative to its
directory. Each case file holds the original evidence fields. The two longer
cases have a summary, one event file per model turn, and separate exported and
graph transcripts. Read the event files in the order listed in the index.

The evidence retains wrapper arrival order and concurrent control completion
order from one run. Those observations can vary across runs.
The assertions cover provider order, the model-call count, the terminal
transcript, and the failure cases independently of wrapper arrival order.
A fresh offline environment passed 20 consecutive runs with warnings treated
as errors. The recorded results matched across runs after omitting the
scheduler-dependent observations.

## Observed behavior

| Case | Observation |
| --- | --- |
| Default scheduling | The turn reached three active tool bodies. In the recorded run, tool callbacks completed in the order `use-A`, `use-F`, `use-Z` for provider order `use-Z`, `use-A`, `use-F`. |
| `max_concurrency=1` | All 15 calls across two turns executed and completed in provider order with peak activity of one. The public setting specifies a concurrency ceiling. The pinned run establishes observed ordering, and the setting's contract leaves ordering unspecified. |
| Provider-order wrapper | A test hook forces a later wrapper invocation to arrive first on both turns. The policy still executed and recorded the 3 first-turn and 12 final-turn calls in the order listed by the model, with peak activity of one. Both tool definitions appeared on each model binding and the probe rejected any `parallel_tool_calls` override. |
| Final allowed turn requests tools | Two model calls completed. All 12 final calls produced results before the benchmark recorded `max_turns`. The first final call returned a C3 error envelope and the other 11 calls ran. The second model input included the first assistant turn and its three results. The completed transcript appended the final assistant turn and its 12 results. |
| Final allowed turn answers | Two model calls completed and the final stop stayed `end_turn`. The completed transcript appended the final assistant turn to the last model input. The final model event included answer text, both thinking blocks and usage. |
| Built-in model-call limiter | `ModelCallLimitMiddleware(exit_behavior="end")` ran the last tools and blocked a second model call at a cap of one. It added `Model call limits exceeded: run limit (1/1)` as an assistant message in graph state. The public `before_model` jump produced the benchmark ending without adding a message. |
| Other terminal stops | Refusal, token cap, an unrecognized stop, and a missing stop dispatched zero tools even when the fixture supplied tool calls. The raw stop was preserved in the model event. The benchmark mapped a missing stop to `unknown` and `model_context_window_exceeded` to `context_too_long`. A `tool_use` response with zero calls kept `tool_use`. |
| Unexpected tool exception | `RuntimeError: scripted tool exception at use-Z` reached the caller. The first handler started and finished, and later handlers never started despite arriving at the wrapper first. The tool-error callback identified `use-Z`; there was no completed tool result or extra model call. |
| Native tool validation | An unknown tool and a malformed argument each returned a correlated `ToolMessage(status="error")` in graph state, with English error text. The next valid call ran. The tool wrapper saw all three results. The unknown tool emitted neither a tool-error nor a tool-end callback, and the invalid argument emitted a `ValidationError` callback. The callback-only reconstruction contained just the valid result. |

The `after_model` hook uses the provider's tool-call IDs to prepare a predecessor
gate for the current turn and ends the graph for terminal provider stops.
`wrap_tool_call` waits for the preceding call to settle and invokes the handler
supplied by `create_agent`. A returned error envelope is a completed call and
releases the next gate. An escaping exception prevents later handlers from
starting. The `before_model` hook counts completed assistant turns in the
fresh per-question history and jumps to the end at the cap. The recursion limit
is a backstop.

Public model-start and model-end callbacks expose the model input and completed
assistant response. The tool-end callback exposes a registered tool's returned
message, including a returned C3 error envelope. For both cap endings the probe
joined the last model input with the terminal callback events and matched
the graph transcript. It verified event order and turn numbers, call IDs and
inputs, thinking blocks, text, usage, and real C3 envelope shapes. The fixture
includes dummy summarized, empty, and redacted thinking blocks so history
retention is visible in the evidence.

## Compatibility and follow-up

- `ToolCallRequest` is exported from `langchain.agents.middleware` in these pins.
  The earlier draft imported it from the `langgraph.prebuilt` package root,
  which raised `ImportError`. The draft model's `_generate` also needed the
  base class's positional `stop` and `run_manager` parameters.
- Passing `ToolRuntime[RunContext, AgentState]` to the fixture tool removed
  Pydantic warnings about serializing context as `None` seen with bare
  `ToolRuntime`.
- Exact C3 compatibility for unknown tools and invalid arguments remains open.
  Tool-end callbacks omit framework-generated error results. The public tool
  wrapper observes the correlated results.
- This probe qualifies the async entry point and fresh, non-persisted runs.
  Gateway serialization, signed replay, SDK retries, MLflow tracing, and exact
  benchmark usage and event-field mapping remain separate qualification checks.

### Phase 2 follow-up from sem1

Gateway Phase 1 is blocked on OAuth refresh and SSE usage. Phase 2 implementation
is deferred. On the eventual qualified adapter, probe these cases in both
streaming and nonstreaming modes using the maintained SDK's parsing and assembly.

1. A valid JSON object with schema-invalid values should arrive as a parsed
   `tool_calls` entry.
2. An unknown tool name with a valid JSON object should also arrive as a parsed
   `tool_calls` entry.
3. Non-object JSON or malformed JSON may arrive as `invalid_tool_calls` or
   terminate SDK assembly, depending on the adapter and stream path. Record
   the outcome and available tool IDs from each probe.

Use public `wrap_tool_call` to capture correlated `ToolMessage` results and
apply the existing registry's exact C3 error mapping. Preserve tool IDs,
provider-facing schemas, provider-order dispatch, and `create_agent` iteration.
Make correlation of `invalid_tool_calls` entries with their original tool IDs an
explicit acceptance check. Keep any correlation or mapping that public hooks
cannot support open as a parity gap.
