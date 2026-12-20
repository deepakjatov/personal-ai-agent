import unittest

from app.providers import ProviderError
from app.schemas import ChatRequest
from app.tools import TOOLS, AgentTool, ToolRegistry


def _request(file_tools: bool = True) -> ChatRequest:
    return ChatRequest(
        model="example",
        messages=[{"role": "user", "content": "hello"}],
        file_tools=file_tools,
    )


class ToolRegistryTests(unittest.TestCase):
    def test_default_registry_contains_builtin_tools(self):
        self.assertEqual(
            TOOLS.names(),
            ["find_files", "find_emails", "summarize_emails", "draft_email", "find_drive_files", "read_drive_file"],
        )
        self.assertIsNotNone(TOOLS.get("find_files", _request(file_tools=True)))
        self.assertIsNotNone(TOOLS.get("find_emails", _request(file_tools=True)))
        self.assertIsNotNone(TOOLS.get("summarize_emails", _request(file_tools=True)))
        self.assertIsNotNone(TOOLS.get("draft_email", _request(file_tools=True)))
        self.assertIsNotNone(TOOLS.get("find_drive_files", _request(file_tools=True)))
        self.assertIsNotNone(TOOLS.get("read_drive_file", _request(file_tools=True)))
        self.assertEqual(len(TOOLS.schemas(_request(file_tools=True))), 6)
        self.assertIsNone(TOOLS.get("find_files", _request(file_tools=False)))
        self.assertEqual(len(TOOLS.schemas(_request(file_tools=False))), 5)

    def test_duplicate_registration_rejected(self):
        tool = TOOLS.get("find_files", _request())
        assert tool is not None
        with self.assertRaises(ValueError):
            ToolRegistry([tool, tool])

    def test_unknown_tool_and_invalid_arguments(self):
        self.assertIsNone(TOOLS.get("missing_tool", _request()))
        tool = TOOLS.get("find_files", _request())
        assert tool is not None
        self.assertEqual(tool.parse_arguments({"query": "resume.pdf"}), {"query": "resume.pdf"})
        with self.assertRaises(ProviderError):
            tool.parse_arguments({"query": 123})
        with self.assertRaises(ProviderError):
            tool.parse_arguments({"query": "a" * 351})

    def test_custom_tool_direct_matching(self):
        async def _noop(ctx, args):
            return {"value": args["x"]}, "ok"

        custom = AgentTool(
            name="ping",
            schema={"type": "function", "function": {"name": "ping"}},
            enabled=lambda req: True,
            parse_arguments=lambda args: args,
            start_event=lambda args, direct: {"type": "tool_start", "name": "ping", "direct": direct},
            run=_noop,
            match_direct=lambda prompt: {"x": prompt} if prompt == "/ping" else None,
        )
        registry = ToolRegistry([custom])
        matched = registry.match_direct("/ping", _request())
        self.assertIsNotNone(matched)
        assert matched is not None
        self.assertEqual(matched[0].name, "ping")
        self.assertEqual(matched[1], {"x": "/ping"})
        self.assertIsNone(registry.match_direct("normal chat", _request()))
