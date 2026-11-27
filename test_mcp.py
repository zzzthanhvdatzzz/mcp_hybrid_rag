"""Test MCP server qua stdio: liệt kê tool rồi gọi thật một truy vấn."""
import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = sys.argv[1] if len(sys.argv) > 1 else "server.py"
PY = sys.argv[2] if len(sys.argv) > 2 else sys.executable


async def main():
    params = StdioServerParameters(command=PY, args=[SERVER], env=None)
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = await s.list_tools()
            print("TOOLS:", [t.name for t in tools.tools])
            for name, args in [("kb_stats", {}), ("kb_search", {"query": "hệ thống làm năm việc", "top_k": 2})]:
                res = await s.call_tool(name, args)
                txt = res.content[0].text if res.content else ""
                print(f"\n--- {name} {args}\n{txt[:900]}")


asyncio.run(main())
