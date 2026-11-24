"""The agent loop: the same manual tool-use loop for every arm."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from pharma_eval.agent.cost import Usage
from pharma_eval.agent.llm import LLMClient
from pharma_eval.agent.registry import ToolContext, ToolRegistry

EXCERPT_CHARS = 150


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def to_json(value: Any) -> str:
    """JSON for tool results. Dates and decimals from the drivers become strings."""
    return json.dumps(value, default=str)


@dataclass
class ToolCallLog:
    """One executed tool call, with the full C3 envelope."""

    step: int
    tool_use_id: str
    name: str
    input: Any
    started_at: str
    envelope: dict[str, Any]
    is_error: bool


@dataclass
class AgentRun:
    """Everything one loop produced. The runner turns it into a C4 record."""

    answer: str = ""
    stop_reason: str = ""
    model_turns: int = 0
    usage: Usage = field(default_factory=Usage)
    tool_calls: list[ToolCallLog] = field(default_factory=list)
    messages: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    latency_s: float = 0.0


def _text(content: list[dict[str, Any]]) -> str:
    return "\n\n".join(b["text"] for b in content if b.get("type") == "text").strip()


def _reasoning(content: list[dict[str, Any]]) -> list[str]:
    return [b.get("thinking", "") for b in content if b.get("type") == "thinking"]


def run_agent(
    *,
    llm: LLMClient,
    registry: ToolRegistry,
    system: str,
    user: str,
    ctx: ToolContext,
    max_turns: int = 25,
    clock: Callable[[], float] = time.monotonic,
) -> AgentRun:
    """Run the loop until the model stops, refuses, runs out of tokens or turns."""
    run = AgentRun(messages=[{"role": "user", "content": user}])
    started = clock()
    tools = registry.definitions()
    while True:
        if run.model_turns >= max_turns:
            run.stop_reason = "max_turns"
            break
        turn_started = clock()
        response = llm.create(system=system, messages=run.messages, tools=tools)
        run.model_turns += 1
        run.usage.add(response.usage)
        run.messages.append({"role": "assistant", "content": response.content})
        uses = [b for b in response.content if b.get("type") == "tool_use"]
        run.events.append(
            {
                "ts": utc_now(),
                "type": "model",
                "step": run.model_turns,
                "stop_reason": response.stop_reason,
                "reasoning": _reasoning(response.content),
                "text": _text(response.content),
                "tool_calls": [
                    {"id": u["id"], "name": u["name"], "input": u.get("input")}
                    for u in uses
                ],
                "usage": response.usage.as_dict(),
                "elapsed_s": round(clock() - turn_started, 2),
            }
        )
        text = _text(response.content)
        if text:
            run.answer = text
        if response.stop_reason != "tool_use" or not uses:
            run.stop_reason = response.stop_reason or "unknown"
            break
        results = [_call(registry, ctx, run, use, clock) for use in uses]
        run.messages.append({"role": "user", "content": results})
    run.latency_s = round(clock() - started, 1)
    return run


def _call(
    registry: ToolRegistry,
    ctx: ToolContext,
    run: AgentRun,
    use: dict[str, Any],
    clock: Callable[[], float],
) -> dict[str, Any]:
    started_at = utc_now()
    started = clock()
    envelope = registry.dispatch(use["name"], use.get("input"), ctx).to_dict()
    is_error = envelope.get("error") is not None
    content = to_json(envelope)
    run.tool_calls.append(
        ToolCallLog(
            step=run.model_turns,
            tool_use_id=use["id"],
            name=use["name"],
            input=use.get("input"),
            started_at=started_at,
            envelope=envelope,
            is_error=is_error,
        )
    )
    run.events.append(
        {
            "ts": utc_now(),
            "type": "tool",
            "step": run.model_turns,
            "tool": use["name"],
            "input": use.get("input"),
            "is_error": is_error,
            "result_excerpt": content[:EXCERPT_CHARS],
            "result_chars": len(content),
            "elapsed_s": round(clock() - started, 2),
        }
    )
    block: dict[str, Any] = {
        "type": "tool_result",
        "tool_use_id": use["id"],
        "content": content,
    }
    if is_error:
        block["is_error"] = True
    return block
