"""Modular agent tools package. Register new tools in TOOLS."""

from app.tools.base import AgentTool, ToolContext, ToolOutput, ToolRegistry
from app.tools.drive import DRIVE_READ_TOOL, DRIVE_SEARCH_TOOL
from app.tools.email import EMAIL_DRAFT_TOOL, EMAIL_SEARCH_TOOL, EMAIL_SUMMARIZE_TOOL
from app.tools.files import FILE_SEARCH_TOOL

TOOLS = ToolRegistry([
    FILE_SEARCH_TOOL,
    EMAIL_SEARCH_TOOL,
    EMAIL_SUMMARIZE_TOOL,
    EMAIL_DRAFT_TOOL,
    DRIVE_SEARCH_TOOL,
    DRIVE_READ_TOOL,
])

__all__ = ["AgentTool", "ToolContext", "ToolOutput", "ToolRegistry", "TOOLS"]
