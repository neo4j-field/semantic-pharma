"""Run Phase 1 agent-framework checks against a local scripted chat model."""

import argparse
import asyncio
import json
import platform
from collections import Counter
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from importlib.metadata import version
from pathlib import Path
from typing import Any

from langchain.agents import AgentState, create_agent
from langchain.agents.middleware import (
    ModelCallLimitMiddleware,
    ToolCallRequest,
    after_model,
    before_model,
    wrap_tool_call,
)
from langchain.tools import ToolRuntime, tool
from langchain_core.callbacks import AsyncCallbackHandler, CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.outputs import ChatGeneration, ChatResult, LLMResult
from langchain_core.tools import BaseTool
from langgraph.runtime import Runtime
from pydantic import PrivateAttr

from pharma_semantic.shared.tool_contract import ToolResult

SYSTEM = "Scripted framework qualification."
QUESTION = "Run the scripted benchmark tools."
USAGE = {"input_tokens": 13, "output_tokens": 7, "total_tokens": 20}
SUFFIX = "A further model call would violate the cap."


@dataclass
class ToolSlot:
    predecessor: asyncio.Event | None
    finished: asyncio.Event = field(default_factory=asyncio.Event)


@dataclass
class RunContext:
    max_turns: int
    slots: dict[str, ToolSlot] = field(default_factory=dict)
    tool_failure: Exception | asyncio.CancelledError | None = None
    later_wrapper_arrived: asyncio.Event = field(default_factory=asyncio.Event)
    handler_results: list[ToolMessage] = field(default_factory=list)
    delay_first_arrival: bool = False
    arrivals: list[str] = field(default_factory=list)
    execution: list[tuple[str, str]] = field(default_factory=list)


@before_model(can_jump_to=["end"])
async def cap_turns(
    state: AgentState, runtime: Runtime[RunContext]
) -> dict[str, str] | None:
    if sum(isinstance(message, AIMessage) for message in state["messages"]) >= (
        runtime.context.max_turns
    ):
        return {"jump_to": "end"}
    return None


@after_model(can_jump_to=["end"])
async def honor_provider_stop(
    state: AgentState, runtime: Runtime[RunContext]
) -> dict[str, str] | None:
    response = state["messages"][-1]
    assert isinstance(response, AIMessage)
    if response.response_metadata.get("stop_reason") != "tool_use":
        return {"jump_to": "end"}

    context = runtime.context
    context.slots.clear()
    context.tool_failure = None
    context.later_wrapper_arrived.clear()
    predecessor = None
    for call in response.tool_calls:
        assert call["id"] and call["id"] not in context.slots
        slot = ToolSlot(predecessor)
        context.slots[call["id"]] = slot
        predecessor = slot.finished
    return None


@wrap_tool_call
async def delay_first_wrapper(
    request: ToolCallRequest,
    handler: Callable[[ToolCallRequest], Awaitable[ToolMessage]],
) -> ToolMessage:
    """Vary arrival order in the test before the benchmark policy wrapper."""
    context = request.runtime.context
    call_id = request.tool_call["id"]
    if context.delay_first_arrival and context.slots[call_id].predecessor is None:
        await context.later_wrapper_arrived.wait()
    return await handler(request)


@wrap_tool_call
async def serialize_tool_execution(
    request: ToolCallRequest,
    handler: Callable[[ToolCallRequest], Awaitable[ToolMessage]],
) -> ToolMessage:
    """Gate one framework-selected tool handler on its provider predecessor."""
    context = request.runtime.context
    call_id = request.tool_call["id"]
    slot = context.slots[call_id]
    context.arrivals.append(call_id)
    # A lock would serialize by arrival order. A predecessor gate follows the model.
    if slot.predecessor is not None:
        context.later_wrapper_arrived.set()
        await slot.predecessor.wait()
    try:
        if context.tool_failure is not None:
            raise context.tool_failure
        output = await handler(request)
        assert isinstance(output, ToolMessage)
        context.handler_results.append(output)
        return output
    except (Exception, asyncio.CancelledError) as error:
        context.tool_failure = error
        raise
    finally:
        slot.finished.set()


class ScriptedModel(BaseChatModel):
    responses: list[AIMessage]
    bindings: list[tuple[list[str], dict[str, Any]]]
    _next_response: int = PrivateAttr(default=0)

    @property
    def _llm_type(self) -> str:
        return "phase-1-script"

    def bind_tools(self, tools: Sequence[BaseTool], **kwargs: Any) -> Any:
        self.bindings.append(([registered.name for registered in tools], kwargs))
        return self.bind(**kwargs)

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        response = self.responses[self._next_response]
        self._next_response += 1
        return ChatResult(generations=[ChatGeneration(message=response.model_copy())])


def make_tool(name: str) -> BaseTool:
    @tool(name)
    async def scripted_tool(
        label: str,
        delay_ms: int,
        outcome: str,
        runtime: ToolRuntime[RunContext, AgentState],
    ) -> ToolMessage:
        """Return a local fixture envelope with a measurable execution interval."""
        context = runtime.context
        call_id = runtime.tool_call_id
        context.execution.append(("start", call_id))
        try:
            await asyncio.sleep(delay_ms / 1_000)
            if outcome == "raise":
                raise RuntimeError(f"scripted tool exception at {call_id}")
            error = outcome == "envelope"
            result = (
                ToolResult(result=None, error="fixture") if error else ToolResult(label)
            )
            return ToolMessage(
                content=json.dumps(result.to_dict()),
                name=name,
                tool_call_id=call_id,
                status="error" if error else "success",
            )
        finally:
            context.execution.append(("finish", call_id))

    return scripted_tool


class Capture(AsyncCallbackHandler):
    run_inline = True
    raise_error = True

    def __init__(self) -> None:
        self.requests: list[list[BaseMessage]] = []
        self.completed: list[AIMessage | ToolMessage] = []
        self.tool_errors: list[dict[str, str | None]] = []

    async def on_chat_model_start(
        self, serialized: dict, messages: list[list[BaseMessage]], **kwargs: Any
    ) -> None:
        assert len(messages) == 1
        message_list = messages[0]
        assert isinstance(message_list[0], SystemMessage)
        assert message_list[0].content == SYSTEM
        self.requests.append(message_list.copy())

    async def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        message = response.generations[0][0].message
        assert isinstance(message, AIMessage)
        self.completed.append(message)

    async def on_tool_end(self, output: Any, **kwargs: Any) -> None:
        assert isinstance(output, ToolMessage)
        self.completed.append(output)

    async def on_tool_error(self, error: BaseException, **kwargs: Any) -> None:
        self.tool_errors.append(
            {
                "tool_use_id": kwargs.get("tool_call_id"),
                "error_type": type(error).__name__,
            }
        )


def turns(
    number: int,
    stop_reason: str | None,
    ids: Sequence[str] = (),
    *,
    outcome: str = "success",
    bad_calls: bool = False,
) -> AIMessage:
    calls = [
        {
            "id": call_id,
            "name": "zeta" if index % 2 == 0 else "alpha",
            "args": {
                "label": call_id,
                "delay_ms": 20 if index == 0 else 1,
                "outcome": outcome if index == 0 else "success",
            },
        }
        for index, call_id in enumerate(ids)
    ]
    if bad_calls:
        calls[0]["name"] = "unregistered"
        calls[1]["args"]["delay_ms"] = "not an integer"
    blocks = [
        {"type": "thinking", "thinking": f"summary {number}", "signature": "fake-1"},
        {"type": "thinking", "thinking": "", "signature": "fake-2"},
        {"type": "redacted_thinking", "data": "fake-redaction"},
        {"type": "text", "text": f"Answer or interim text {number}."},
        *[
            {
                "type": "tool_use",
                "id": call["id"],
                "name": call["name"],
                "input": call["args"],
            }
            for call in calls
        ],
    ]
    return AIMessage(
        id=f"assistant-{number}",
        content=blocks,
        tool_calls=calls,
        response_metadata={"stop_reason": stop_reason},
        usage_metadata=USAGE,
    )


def transcript(messages: Sequence[BaseMessage]) -> list[dict[str, Any]]:
    """Represent scripted messages using the baseline's transcript format."""
    result = []
    previous_was_tool = False
    for message in messages:
        if isinstance(message, ToolMessage):
            block = {
                "type": "tool_result",
                "tool_use_id": message.tool_call_id,
                "content": message.content,
            }
            if message.status == "error":
                block["is_error"] = True
            if previous_was_tool:
                result[-1]["content"].append(block)
            else:
                result.append({"role": "user", "content": [block]})
        elif isinstance(message, AIMessage):
            result.append({"role": "assistant", "content": message.content})
        elif isinstance(message, HumanMessage):
            result.append({"role": "user", "content": message.content})
        else:
            assert message.type == "system"
            assert message.content == SYSTEM
        previous_was_tool = isinstance(message, ToolMessage)
    return result


def export_events(completed: Sequence[AIMessage | ToolMessage]) -> list[dict]:
    """Export framework completions without generated IDs, clocks or latencies."""
    events = []
    calls = {}
    step = 0
    for message in completed:
        if isinstance(message, AIMessage):
            step += 1
            blocks = [block for block in message.content if isinstance(block, dict)]
            tools = [
                {"id": call["id"], "name": call["name"], "input": call["args"]}
                for call in message.tool_calls
            ]
            calls = {call["id"]: call for call in tools}
            events.append(
                {
                    "type": "model",
                    "step": step,
                    "stop_reason": message.response_metadata.get("stop_reason"),
                    "text": "\n\n".join(
                        b["text"] for b in blocks if b["type"] == "text"
                    ),
                    "reasoning": [
                        b["thinking"] for b in blocks if b["type"] == "thinking"
                    ],
                    "usage": message.usage_metadata,
                    "tool_calls": tools,
                }
            )
        else:
            call = calls[message.tool_call_id]
            events.append(
                {
                    "type": "tool",
                    "step": step,
                    "tool": call["name"],
                    "input": call["input"],
                    "tool_use_id": message.tool_call_id,
                    "is_error": message.status == "error",
                    "envelope": json.loads(message.content),
                }
            )
    return events


async def exercise(
    script: list[AIMessage],
    *,
    policy: str = "ordered",
    max_turns: int = 1,
    delay_first_arrival: bool = False,
    expected_error: str | None = None,
) -> dict[str, Any]:
    context = RunContext(max_turns, delay_first_arrival=delay_first_arrival)
    capture = Capture()
    model = ScriptedModel(
        cache=False,
        responses=[*script, AIMessage(content=SUFFIX)],
        bindings=[],
    )
    middleware = [honor_provider_stop, cap_turns]
    config = {"recursion_limit": 4 * max_turns + 10, "callbacks": [capture]}
    if policy in {"concurrency_limit", "built_in_cap"}:
        config["max_concurrency"] = 1
    if policy == "built_in_cap":
        middleware = [
            honor_provider_stop,
            ModelCallLimitMiddleware(run_limit=max_turns, exit_behavior="end"),
        ]
    if policy == "ordered":
        if delay_first_arrival:
            middleware.append(delay_first_wrapper)
        middleware.append(serialize_tool_execution)
    agent = create_agent(
        model,
        tools=[make_tool("alpha"), make_tool("zeta")],
        system_prompt=SYSTEM,
        context_schema=RunContext,
        middleware=middleware,
    )
    graph_messages = []
    observed_error = None
    try:
        async with asyncio.timeout(5):
            async for part in agent.astream(
                {"messages": [HumanMessage(QUESTION)]},
                config=config,
                context=context,
                stream_mode="values",
                version="v2",
            ):
                graph_messages = part["data"]["messages"]
    except RuntimeError as error:
        if str(error) != expected_error:
            raise
        observed_error = {"type": type(error).__name__, "message": str(error)}
    else:
        assert expected_error is None

    assert len(capture.requests) == len(script)
    assert len(model.bindings) == len(script)
    assert all(
        names == ["alpha", "zeta"] and "parallel_tool_calls" not in kwargs
        for names, kwargs in model.bindings
    )
    events = export_events(capture.completed)
    requests = [transcript(request) for request in capture.requests]
    last_model_at = max(
        index
        for index, message in enumerate(capture.completed)
        if isinstance(message, AIMessage)
    )
    terminal = capture.completed[last_model_at:]
    final_transcript = requests[-1] + transcript(terminal)
    last_response = terminal[0]
    assert isinstance(last_response, AIMessage)
    stop_reason = last_response.response_metadata.get("stop_reason") or "unknown"
    if stop_reason == "model_context_window_exceeded":
        stop_reason = "context_too_long"
    if (
        stop_reason == "tool_use"
        and last_response.tool_calls
        and len(capture.requests) == max_turns
    ):
        stop_reason = "max_turns"
    counts = Counter(phase for phase, _ in context.execution)
    active = peak = 0
    for phase, _ in context.execution:
        active += 1 if phase == "start" else -1
        peak = max(peak, active)
    assert active == 0 and counts["start"] == counts["finish"]

    return {
        "stop_reason": stop_reason if observed_error is None else None,
        "error": observed_error,
        "callback_tool_errors": capture.tool_errors,
        "handler_results": [
            {"tool_use_id": message.tool_call_id, "status": message.status}
            for message in context.handler_results
        ],
        "model_turns": len(capture.requests),
        "peak_active_tools": peak,
        "tool_wrapper_arrivals": context.arrivals,
        "tool_execution": context.execution,
        "model_inputs": requests,
        "events": events,
        "graph_transcript": transcript(graph_messages),
        "exported_transcript": final_transcript,
    }


def assert_serial(record: dict[str, Any], call_ids: Sequence[str]) -> None:
    assert record["peak_active_tools"] == int(bool(call_ids))
    assert record["tool_execution"] == [
        (phase, call_id) for call_id in call_ids for phase in ("start", "finish")
    ]
    assert [
        event["tool_use_id"] for event in record["events"] if event["type"] == "tool"
    ] == list(call_ids)
    assert record["graph_transcript"] == record["exported_transcript"]


async def qualify() -> dict[str, Any]:
    first = ("use-Z", "use-A", "use-F")
    final = tuple(f"last-{index}" for index in (9, 2, 4, 11, 0, 10, 5, 1, 7, 6, 3, 8))
    first_turn = turns(1, "tool_use", first)
    cases = {}

    cases["default_overlap"] = await exercise([first_turn], policy="default")
    assert cases["default_overlap"]["peak_active_tools"] > 1
    assert cases["default_overlap"]["tool_execution"][:2] != [
        ("start", first[0]),
        ("finish", first[0]),
    ]

    cases["max_concurrency_one"] = await exercise(
        [first_turn, turns(2, "tool_use", final)],
        policy="concurrency_limit",
        max_turns=2,
    )
    assert_serial(cases["max_concurrency_one"], (*first, *final))

    cap = await exercise([first_turn], policy="built_in_cap")
    cases["built_in_cap"] = cap
    assert cap["stop_reason"] == "max_turns"
    assert cap["graph_transcript"][:-1] == cap["exported_transcript"]
    assert cap["graph_transcript"][-1] == {
        "role": "assistant",
        "content": "Model call limits exceeded: run limit (1/1)",
    }

    capped = await exercise(
        [first_turn, turns(2, "tool_use", final, outcome="envelope")],
        max_turns=2,
        delay_first_arrival=True,
    )
    cases["ordered_final_tools"] = capped
    assert_serial(capped, (*first, *final))
    assert capped["tool_wrapper_arrivals"][0] != first[0]
    assert capped["tool_wrapper_arrivals"][len(first)] != final[0]
    assert capped["stop_reason"] == "max_turns"
    assert capped["model_inputs"][-1] == capped["exported_transcript"][:-2]
    assert capped["model_inputs"][-1][-2]["content"] == first_turn.content
    terminal_results = capped["exported_transcript"][-1]["content"]
    assert [result["tool_use_id"] for result in terminal_results] == list(final)
    assert terminal_results[0]["is_error"]
    assert (
        json.loads(terminal_results[0]["content"])
        == ToolResult(result=None, error="fixture").to_dict()
    )
    assert [(event["type"], event["step"]) for event in capped["events"]] == [
        ("model", 1),
        *[("tool", 1)] * len(first),
        ("model", 2),
        *[("tool", 2)] * len(final),
    ]
    assert sum(event.get("is_error", False) for event in capped["events"]) == 1

    answered = await exercise([first_turn, turns(2, "end_turn")], max_turns=2)
    cases["ordered_final_answer"] = answered
    assert_serial(answered, first)
    assert answered["stop_reason"] == "end_turn"
    assert answered["model_inputs"][-1] == answered["exported_transcript"][:-1]
    assert answered["events"][-1]["text"] == "Answer or interim text 2."
    assert answered["events"][-1]["reasoning"] == ["summary 2", ""]
    assert answered["events"][-1]["usage"] == USAGE

    for stop, benchmark_stop in (
        ("refusal", "refusal"),
        ("max_tokens", "max_tokens"),
        ("future_stop", "future_stop"),
        (None, "unknown"),
        ("model_context_window_exceeded", "context_too_long"),
    ):
        terminal = turns(1, stop, first)
        record = await exercise([terminal])
        assert_serial(record, ())
        assert record["stop_reason"] == benchmark_stop
        assert record["events"][-1]["stop_reason"] == stop
        assert record["exported_transcript"][-1]["content"] == terminal.content
        cases[stop or "absent_stop"] = record

    no_calls = await exercise([turns(1, "tool_use")])
    assert_serial(no_calls, ())
    assert no_calls["stop_reason"] == "tool_use"
    cases["tool_use_without_calls"] = no_calls

    invalid_calls = await exercise([turns(1, "tool_use", first, bad_calls=True)])
    native_results = invalid_calls["graph_transcript"][-1]["content"]
    assert [result["tool_use_id"] for result in native_results] == list(first)
    assert [result.get("is_error", False) for result in native_results] == [
        True,
        True,
        False,
    ]
    assert "unregistered is not a valid tool" in native_results[0]["content"]
    assert "delay_ms" in native_results[1]["content"]
    assert invalid_calls["handler_results"] == [
        {"tool_use_id": call_id, "status": status}
        for call_id, status in zip(first, ("error", "error", "success"), strict=True)
    ]
    assert invalid_calls["callback_tool_errors"] == [
        {"tool_use_id": first[1], "error_type": "ValidationError"},
    ]
    assert [event.get("tool_use_id") for event in invalid_calls["events"]] == [
        None,
        first[2],
    ]
    assert invalid_calls["tool_execution"] == [
        ("start", first[2]),
        ("finish", first[2]),
    ]
    cases["native_tool_validation_errors"] = invalid_calls

    hard_error = await exercise(
        [turns(1, "tool_use", first, outcome="raise")],
        delay_first_arrival=True,
        expected_error=f"scripted tool exception at {first[0]}",
    )
    assert hard_error["tool_wrapper_arrivals"][0] != first[0]
    assert hard_error["tool_execution"] == [("start", first[0]), ("finish", first[0])]
    assert len(hard_error["events"]) == 1
    assert hard_error["callback_tool_errors"] == [
        {"tool_use_id": first[0], "error_type": "RuntimeError"},
    ]
    assert hard_error["handler_results"] == []
    cases["ordered_tool_exception"] = hard_error

    return {
        "python": platform.python_version(),
        "platform": f"{platform.system()} {platform.machine()}",
        "versions": {
            package: version(package)
            for package in (
                "langchain",
                "langchain-core",
                "langgraph",
                "langgraph-prebuilt",
            )
        },
        "cases": cases,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("evidence.json"))
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run the probe with Python assertions enabled")
    evidence = asyncio.run(qualify())
    args.output.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n")
    for case in evidence["cases"]:
        print(f"PASS {case}")
