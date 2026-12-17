"""Provider-neutral LLM interface used by the agent graph.

Messages are plain dicts:
  {"role": "user", "text": str}
  {"role": "assistant", "turn": LLMTurn}
  {"role": "tool", "call": ToolCall, "content": str}
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Protocol


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass
class LLMTurn:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    raw: Any = None   # provider-native message, replayed as-is to keep provider state (e.g. thought signatures)
    stop_reason: str = ""   # why the provider stopped (e.g. STOP, MAX_TOKENS); explains empty replies


class LLM(Protocol):
    name: str

    def generate(self, system: str, messages: list[dict], tools: list[dict], allow_tools: bool = True) -> LLMTurn:
        ...


class ScriptedLLM:
    """Returns pre-written turns in order. Used in tests to drive the graph without an API.

    Each script entry is an LLMTurn, or a function(messages, tools) -> LLMTurn for responses that
    depend on what the agent has seen so far.
    """

    name = "scripted"

    def __init__(self, script: list[LLMTurn | Callable[[list[dict], list[dict]], LLMTurn]]):
        self.script = list(script)
        self.calls: list[dict] = []

    def generate(self, system: str, messages: list[dict], tools: list[dict], allow_tools: bool = True) -> LLMTurn:
        self.calls.append({"system": system, "messages": list(messages), "tools": tools, "allow_tools": allow_tools})
        if not self.script:
            raise RuntimeError("scripted LLM ran out of responses")
        step = self.script.pop(0)
        return step(messages, tools) if callable(step) else step
