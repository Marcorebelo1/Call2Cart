"""Compare browser state retention with the existing and explicit client lifetimes."""

import argparse
import asyncio
import json
from contextlib import nullcontext
from pathlib import Path
from time import perf_counter

from fastmcp import Client
from fastmcp.server import create_proxy

from mcp_server.proxy import build_playwright_client


async def probe(cli: Path, output: Path, persistent: bool) -> dict:
    start = perf_counter()
    backend = build_playwright_client(output, cli=cli, extra_args=("--isolated", "--headless"))
    try:
        async with backend if persistent else nullcontext():
            proxy = create_proxy(backend)
            async with Client(proxy) as front:
                tools = await front.list_tools()
                names = {tool.name for tool in tools}
                assert {"browser_navigate", "browser_snapshot"} <= names
                await front.call_tool("browser_navigate", {"url": "https://example.com"})
                snapshot = await front.call_tool("browser_snapshot", {})
                content = "\n".join(item.text for item in snapshot.content if hasattr(item, "text"))
                retained = "Page URL: https://example.com" in content and "Example Domain" in content
                return {"persistent": persistent, "session_retained": retained,
                        "duration_s": round(perf_counter() - start, 3), "tool_calls": 2}
    finally:
        await backend.close()


async def main(cli: Path, output: Path):
    output.mkdir(parents=True, exist_ok=True)
    results = []
    for persistent in (False, True):
        result = await probe(cli, output / str(persistent), persistent)
        results.append(result)
        print(json.dumps(result), flush=True)
    (output / "session-probe.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    assert all(result["session_retained"] for result in results), "Browser state was lost between calls."


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--playwright-cli", required=True, type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("tests/artifacts/poc-session-probe"))
    args = parser.parse_args()
    asyncio.run(main(args.playwright_cli, args.output_dir))
