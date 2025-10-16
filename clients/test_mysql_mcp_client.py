import asyncio
from mcp.client.stdio import stdio_client, StdioServerParameters
from mcp.client.session import ClientSession


async def main() -> None:
    # Start the MCP server via stdio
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
    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            # Initialize session and fetch capabilities
            await session.initialize()

            # List server tools
            tools = await session.list_tools()
            print("Tools available:")
            for tool in tools.tools:
                print(f" - {tool.name}: {tool.description}")

            # Call get_all_tables
            if any(t.name == "get_all_tables" for t in tools.tools):
                result = await session.call_tool("get_all_tables", arguments={})
                print("\nget_all_tables ->", result.content[0].text if result.content else result)

            # Call get_schema
            if any(t.name == "get_schema" for t in tools.tools):
                result = await session.call_tool("get_schema", arguments={})
                print("\nget_schema ->")
                print(result.content[0].text[:1000] if result.content else result)

            # Call execute_read_query with a safe query
            if any(t.name == "execute_read_query" for t in tools.tools):
                result = await session.call_tool(
                    "execute_read_query",
                    arguments={"query": "SELECT 1 AS one"},
                )
                print("\nexecute_read_query(SELECT 1) ->", result.content[0].text if result.content else result)


if __name__ == "__main__":
    asyncio.run(main())


