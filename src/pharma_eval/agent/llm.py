"""The model client seam.

The agent loop and the grader call Claude only through LLMClient.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from pharma_eval.agent.cost import Usage


class LLMError(Exception):
    """The API call failed after the SDK's retries. The runner records it as infra."""


@dataclass
class LLMResponse:
    """One assistant message, with content blocks as plain dicts."""

    content: list[dict[str, Any]]
    stop_reason: str | None
    usage: Usage = field(default_factory=Usage)
    model: str = ""


class LLMClient(Protocol):
    def create(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        output_format: dict[str, Any] | None = None,
    ) -> LLMResponse: ...


def usage_from_api(usage: Any) -> Usage:
    return Usage(
        input_tokens=usage.input_tokens or 0,
        output_tokens=usage.output_tokens or 0,
        cache_read_input_tokens=getattr(usage, "cache_read_input_tokens", None) or 0,
        cache_creation_input_tokens=getattr(usage, "cache_creation_input_tokens", None)
        or 0,
    )


class AnthropicMessagesClient:
    """Streams one Messages API call and returns the final message.

    Settings match the original runs: adaptive thinking with summarized display,
    effort from the harness config, and top-level prompt caching. There is no forced
    tool choice and no prefill. The SDK retries 408, 409, 429 and 5xx itself.
    """

    def __init__(
        self,
        model: str,
        max_tokens: int,
        effort: str,
        thinking_display: str = "summarized",
        max_retries: int = 5,
        client: Any = None,
    ) -> None:
        if client is None:
            import anthropic

            client = anthropic.Anthropic(max_retries=max_retries)
        self._client = client
        self.model = model
        self.max_tokens = max_tokens
        self.effort = effort
        self.thinking_display = thinking_display

    def create(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        output_format: dict[str, Any] | None = None,
    ) -> LLMResponse:
        import anthropic

        output_config: dict[str, Any] = {"effort": self.effort}
        if output_format is not None:
            output_config["format"] = output_format
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": system,
            "messages": messages,
            "thinking": {"type": "adaptive", "display": self.thinking_display},
            "output_config": output_config,
            "cache_control": {"type": "ephemeral"},
        }
        if tools:
            kwargs["tools"] = tools
        try:
            with self._client.messages.stream(**kwargs) as stream:
                message = stream.get_final_message()
        except anthropic.APIError as exc:
            raise LLMError(f"{type(exc).__name__}: {exc}") from exc
        return LLMResponse(
            content=[
                block.model_dump(mode="json", exclude_none=True)
                for block in message.content
            ],
            stop_reason=message.stop_reason,
            usage=usage_from_api(message.usage),
            model=message.model,
        )
