"""Provider-neutral message format:
{"role": "system|user|assistant|tool", "content": str, "tool_calls": [{"id","name","args"}],
 "tool_call_id": str, "name": str, "raw": {"provider": str, "items": [...]}}
"""
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any


class LLMError(Exception):
    pass


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]


@dataclass
class LLMResult:
    text: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    raw: dict[str, Any] | None = None

    def message(self) -> dict[str, Any]:
        return {"role": "assistant", "content": self.text, "tool_calls": self.tool_calls, "raw": self.raw}


@dataclass
class Capabilities:
    streaming: bool = True
    tools: bool = True
    structured_output: bool = True
    temperature: bool = True


class Provider(ABC):
    name: str

    def __init__(self, api_key: str):
        self.api_key = api_key

    def capabilities(self, model: str) -> Capabilities:
        return Capabilities()

    @abstractmethod
    def stream(
        self, messages: list[dict], model: str, *, tools: list[ToolSpec] | None = None,
        temperature: float = 0.7, max_tokens: int = 4096, schema: dict | None = None,
    ) -> AsyncIterator[tuple[str, Any]]:
        """Yields ("text", delta) events, then one ("done", LLMResult)."""

    @abstractmethod
    async def embed(self, texts: list[str], model: str, dim: int, *, query: bool = False) -> tuple[list[list[float]], int]:
        """Returns (vectors, input_tokens)."""
