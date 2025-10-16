import asyncio
from typing import Any, Dict

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


async def run_query_via_mcp(query: str) -> Dict[str, Any]:
    """Execute a read-only SQL query using the MySQL MCP server and return results.

    Expects the server at server/mysql_mcp_server.py. Returns a dict with keys:
    {"ok": bool, "data": Any | None, "error": str | None}
    """
    server = StdioServerParameters(
        command="python3",
        args=[
            "/Users/divyahegde/Documents/Projects/Nutrition Project/server/mysql_mcp_server.py",
        ],
        env={
            "FASTMCP_NO_BANNER": "1",
            "FASTMCP_SUPPRESS_BANNER": "1",
        },
    )

    try:
        async with stdio_client(server) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()

                tools = await session.list_tools()
                has_tool = any(t.name == "execute_read_query" for t in tools.tools)
                if not has_tool:
                    return {"ok": False, "data": None, "error": "execute_read_query tool not found"}

                result = await session.call_tool(
                    "execute_read_query",
                    arguments={"query": query},
                )

                # The MCP SDK returns content blocks; we expect a single text block with JSON-like text
                if result.content:
                    data_text = result.content[0].text
                    
                    # Check if this is an error message (contains error indicators)
                    error_indicators = [
                        "Error calling tool",
                        "You have an error in your SQL syntax",
                        "MySQLInterfaceError",
                        "ProgrammingError",
                        "mysql.connector.errors"
                    ]
                    
                    if any(indicator in data_text for indicator in error_indicators):
                        # This is an error - return it with ok=False and full error details
                        return {"ok": False, "data": data_text, "error": "SQL execution error"}
                    
                    # Check if the result is an empty list or null
                    if data_text == "[]" or data_text == "null" or not data_text.strip():
                        return {"ok": True, "data": "No rows present in data", "error": None}
                    
                    # This is a successful query result
                    return {"ok": True, "data": data_text, "error": None}
                
                return {"ok": True, "data": "No rows present in data", "error": None}
    except Exception as exc:  # Guard to keep the agent robust
        return {"ok": False, "data": None, "error": str(exc)}


def run_query_sync(query: str) -> Dict[str, Any]:
    """Synchronous helper for LangGraph nodes to call the async MCP function."""
    return asyncio.run(run_query_via_mcp(query))


async def get_schema_via_mcp() -> Dict[str, Any]:
    """Fetch database schema using the MySQL MCP server."""
    server = StdioServerParameters(
        command="python3",
        args=[
            "/Users/divyahegde/Documents/Projects/Nutrition Project/server/mysql_mcp_server.py",
        ],
        env={
            "FASTMCP_NO_BANNER": "1",
            "FASTMCP_SUPPRESS_BANNER": "1",
        },
    )

    try:
        async with stdio_client(server) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                has_tool = any(t.name == "get_schema" for t in tools.tools)
                if not has_tool:
                    return {"ok": False, "data": None, "error": "get_schema tool not found"}
                result = await session.call_tool("get_schema", arguments={})
                if result.content:
                    return {"ok": True, "data": result.content[0].text, "error": None}
                return {"ok": True, "data": None, "error": None}
    except Exception as exc:
        return {"ok": False, "data": None, "error": str(exc)}


def get_schema_sync() -> Dict[str, Any]:
    return asyncio.run(get_schema_via_mcp())


