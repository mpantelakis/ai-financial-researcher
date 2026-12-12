from typing import Any
from pydantic import FileUrl

from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools
from mcp import ClientSession, types
from mcp.shared.context import RequestContext

from microservices.shared.config import REPORTS_DIR


async def list_roots(
    _context: RequestContext[ClientSession, Any],
) -> types.ListRootsResult:
    return types.ListRootsResult(
        roots=[
            types.Root(
                uri=FileUrl(REPORTS_DIR.resolve().as_uri()),
                name=REPORTS_DIR.name,
            )
        ]
    )


def create_mcp_client() -> MultiServerMCPClient:
    return MultiServerMCPClient(
        {
            "filesystem": {
                "command": "npx",
                "args": [
                    "-y",
                    "@modelcontextprotocol/server-filesystem",
                    str(REPORTS_DIR.resolve()),
                ],
                "transport": "stdio",
                "session_kwargs": {"list_roots_callback": list_roots},
            }
        }
    )


async def get_file_tools(session: ClientSession) -> list[BaseTool]:
    all_mcp_tools = await load_mcp_tools(session)
    file_tools = [
        tool for tool in all_mcp_tools if tool.name in {"read_file", "write_file"}
    ]
    if not file_tools:
        raise RuntimeError("No MCP read or write file tools found.")
    return file_tools
