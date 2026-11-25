"""Scripted model, tool middleware and callbacks for the framework probe."""

import asyncio
import json
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from langchain.agents import AgentState
from langchain.agents.middleware import (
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
