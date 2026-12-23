"""Do the connectors start and list their tools?   .venv/bin/python tests/test_start.py"""
import asyncio, pathlib
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
ROOT = pathlib.Path(__file__).resolve().parents[1]

async def main():
    for name in ("telegram", "studio", "planner", "trends", "buffer", "meta", "youtube", "email"):
        p = StdioServerParameters(command=str(ROOT / ".venv/bin/python"), args=[f"mcp/{name}/server.py"], cwd=str(ROOT))
        async with stdio_client(p) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                tools = (await s.list_tools()).tools
                print(f"{name}: {', '.join(t.name for t in tools)}")
                if name == "studio":
                    res = await s.call_tool("list_videos", {})
                    print("  list_videos:", res.content[0].text[:200].replace("\n", " "))
asyncio.run(main())
