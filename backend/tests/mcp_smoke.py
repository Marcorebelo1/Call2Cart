import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main() -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).parents[1] / "mcp_server" / "proxy.py")],
        cwd=str(Path(__file__).parents[1]),
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            print("Available tools:")
            for tool in tools:
                print(f"- {tool.name}: {tool.description or ''}")

            navigate = next((tool for tool in tools if "navigate" in tool.name), None)
            snapshot = next((tool for tool in tools if "snapshot" in tool.name), None)
            if navigate is None or snapshot is None:
                raise SystemExit("Expected navigate and snapshot tools were not exposed.")

            result = await session.call_tool(navigate.name, {"url": "https://example.com"})
            print(f"\nNavigation result (is_error={result.is_error}):")
            for item in result.content:
                if hasattr(item, "text"):
                    print(item.text)
            if result.is_error:
                raise SystemExit("Navigation tool returned an error.")

            result = await session.call_tool(snapshot.name, {})
            print(f"\nSnapshot result (is_error={result.is_error}):")
            for item in result.content:
                if hasattr(item, "text"):
                    print(item.text[:5000])
            if result.is_error:
                raise SystemExit("Snapshot tool returned an error.")


if __name__ == "__main__":
    asyncio.run(main())
