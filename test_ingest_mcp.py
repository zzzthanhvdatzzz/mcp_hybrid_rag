"""Test 2 tool mới: kb_ingest (chạy nền) + kb_ingest_status, qua stdio MCP thật."""
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = sys.argv[1]
PY = sys.argv[2]


async def main():
    env = dict(
        {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "LC_ALL", "XDG_RUNTIME_DIR")},
        HRAG_DATA=os.environ["HRAG_DATA"],
        HRAG_COLLECTION=os.environ.get("HRAG_COLLECTION", "kb_sample"),
    )
    params = StdioServerParameters(command=PY, args=[SERVER], env=env)
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            print("TOOLS:", [t.name for t in (await s.list_tools()).tools])

            bad = await s.call_tool("kb_ingest", {"paths": "/etc/passwd"})
            print("\n--- từ chối file ngoài thư mục cho phép:\n", bad.content[0].text[:300])

            ok = await s.call_tool("kb_ingest", {"paths": str(Path("data/docs/demo.md").resolve())})
            print("\n--- bắt đầu nạp:\n", ok.content[0].text[:500])

            for i in range(3):
                await asyncio.sleep(25)
                st = await s.call_tool("kb_ingest_status", {})
                d = json.loads(st.content[0].text)
                print(f"\n--- lần {i+1}: dang_chay={d.get('dang_chay')} xong={d.get('xong')}")
                for line in (d.get("dong_cuoi") or [])[-3:]:
                    print("   ", line)


asyncio.run(main())
