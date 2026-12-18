from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel


@dataclass
class ToolExecutionContext:
    db: Any
    user_id: str
    session_id: str
    rag_threshold: float


@dataclass
class RegisteredTool:
    name: str
    description: str
    args_schema: type[BaseModel]
    handler: Callable[[ToolExecutionContext, BaseModel], Awaitable[dict[str, Any]]]
    intents: set[str] = field(default_factory=set)
    source: str = "local"  # local | mcp
    is_write_op: bool = False

    def to_openai_tool(self) -> dict[str, Any]:
        schema = self.args_schema.model_json_schema()
        schema.pop("title", None)
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": schema,
            },
        }


class ToolRegistry:
    """Central registry for local service tools and MCP-adapted tools with dynamic intent filtering."""

    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}

    def register(self, tool: RegisteredTool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> RegisteredTool | None:
        return self._tools.get(name)

    def list_all(self) -> list[RegisteredTool]:
        return list(self._tools.values())

    def get_tools_for_intent(self, intent: str) -> list[RegisteredTool]:
        matched = [t for t in self._tools.values() if not t.intents or intent in t.intents]
        return matched if matched else list(self._tools.values())


tool_registry = ToolRegistry()
