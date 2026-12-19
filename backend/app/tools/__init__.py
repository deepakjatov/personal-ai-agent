"""Modular agent tools package. Register new tools in TOOLS."""

from app.tools.base import AgentTool, ToolContext, ToolRegistry
from app.tools.files import FILE_SEARCH_TOOL

TOOLS = ToolRegistry([
    FILE_SEARCH_TOOL,
])

__all__ = ["AgentTool", "ToolContext", "ToolRegistry", "TOOLS"]
