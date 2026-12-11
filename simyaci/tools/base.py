"""Core tool types: ToolResult, Tool (ABC), ToolRegistry."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

from pydantic import BaseModel


class ToolResult(BaseModel):
    """Result returned by every tool execution."""

    ok: bool
    output: str = ""
    error: str | None = None


class Tool(ABC):
    """Base class for all tools.

    Subclasses must define:
- name: str
- description: str
- args_schema: type[BaseModel]
- async execute(self, args: BaseModel) -> ToolResult
    """

    name: str
    description: str
    args_schema: type[BaseModel]

    @abstractmethod
    async def execute(self, args: BaseModel) -> ToolResult:
        """Execute the tool with the given validated args."""
        ...


class ToolRegistry:
    """Simple registry for tools: register, get, list schemas, validate+execute."""

    _default_instance: Optional["ToolRegistry"] = None

    def __init__(self) -> None:
        self._tools: Dict[str, Tool] = {}
        self._schemas: Dict[str, type[BaseModel]] = {}

    @classmethod
    def get_instance(cls) -> "ToolRegistry":
        if cls._default_instance is None:
            from .registry import build_default_registry
            cls._default_instance = build_default_registry()
        return cls._default_instance

    def register(self, tool: Tool) -> None:
        """Register a tool instance."""
        self._tools[tool.name] = tool
        self._schemas[tool.name] = tool.args_schema

    def get(self, name: str) -> Tool:
        """Retrieve a registered tool by name."""
        if name not in self._tools:
            raise KeyError(f"Tool not found: {name}")
        return self._tools[name]

    def list_schemas(self) -> Dict[str, type[BaseModel]]:
        """Return a mapping of tool name -> args_schema."""
        return dict(self._schemas)

    def get_tools_schema(self) -> list[dict[str, Any]]:
        """Return OpenAI/llama-server compatible function tool definitions."""
        tools_list: list[dict[str, Any]] = []
        for tool in self._tools.values():
            schema = tool.args_schema.model_json_schema()
            schema.pop("title", None)
            tools_list.append(
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": schema,
                    },
                }
            )
        return tools_list

    async def validate_and_execute(self, name: str, raw_args: dict[str, Any]) -> ToolResult:
        """Validate raw_args against the tool's args_schema and execute it."""
        tool = self.get(name)
        try:
            parsed = tool.args_schema(**raw_args)
        except Exception as exc:
            return ToolResult(ok=False, error=str(exc))
        return await tool.execute(parsed)