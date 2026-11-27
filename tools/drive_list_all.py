#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Liet ke TOAN BO item cua mot folder Drive (cuon grid) qua CDP.
Dung: ~/.venv-docx/bin/python drive_list_all.py <folder_url> <out.json>
"""
import asyncio, json, sys, urllib.request
import websockets


def http_json(path):
    with urllib.request.urlopen("http://127.0.0.1:9222" + path, timeout=10) as r:
        return json.load(r)


class CDP:
    def __init__(s, ws):
        s.ws_url = ws; s.ws = None; s._id = 0; s.session = None

    async def connect(s):
        s.ws = await websockets.connect(s.ws_url, max_size=200 * 1024 * 1024)

    async def send(s, method, params=None, sess=None):
        s._id += 1; mid = s._id
        m = {"id": mid, "method": method, "params": params or {}}
        if sess: m["sessionId"] = sess
        await s.ws.send(json.dumps(m))
        while True:
            d = json.loads(await asyncio.wait_for(s.ws.recv(), timeout=180))
            if d.get("id") == mid:
                if "error" in d: raise RuntimeError(f"{method}: {d['error']}")
                return d.get("result", {})

    async def notify(s, method, params=None, sess=None):
        s._id += 1
        m = {"id": s._id, "method": method, "params": params or {}}
        if sess: m["sessionId"] = sess
        await s.ws.send(json.dumps(m))

    async def attach(s, tid):
        r = await s.send("Target.attachToTarget", {"targetId": tid, "flatten": True})
        s.session = r["sessionId"]

    async def ev(s, expr):
        r = await s.send("Runtime.evaluate",
                         {"expression": expr, "returnByValue": True, "awaitPromise": True}, s.session)
        if r.get("exceptionDetails"):
            return {"__error__": str(r["exceptionDetails"].get("text"))}
        return r.get("result", {}).get("value")


EXTRACT = r"""(() => {
  const out=[], seen=new Set();
  for (const el of document.querySelectorAll('[data-id][role="gridcell"]')) {
    const id=el.getAttribute('data-id');
    if(seen.has(id)) continue;
    seen.add(id);
    const al=el.getAttribute('aria-label')||'';
    out.push({id, al, tc:(el.textContent||'').replace(/\s+/g,' ').trim().slice(0,180)});
  }
  return JSON.stringify(out);
})()"""

SCROLL = r"""(() => {
  let moved = 0;
  const cands = [document.scrollingElement, document.querySelector('[role="main"]'),
                 ...document.querySelectorAll('div[style*="overflow"]')];
  for (const c of cands) {
    if (!c) continue;
    const before = c.scrollTop;
    c.scrollTop = before + 1600;
    if (c.scrollTop !== before) moved++;
  }
  window.scrollBy(0, 1600);
  return moved;
})()"""


async def main():
    url, out_path = sys.argv[1], sys.argv[2]
    cdp = CDP(http_json("/json/version")["webSocketDebuggerUrl"])
    await cdp.connect()
    tab = next((t for t in http_json("/json/list")
                if t.get("type") == "page" and "drive.google.com" in (t.get("url") or "")), None)
    tid = tab["id"]
    await cdp.attach(tid)
    await cdp.notify("Page.enable", sess=cdp.session)
    await cdp.send("Target.activateTarget", {"targetId": tid})
    await cdp.send("Page.bringToFront", sess=cdp.session)
    await cdp.send("Page.navigate", {"url": url}, cdp.session)
    await asyncio.sleep(10)

    all_items = {}
    stagnant = 0
    for i in range(60):
        raw = await cdp.ev(EXTRACT)
        try:
            items = json.loads(raw)
        except Exception:
            items = []
        before = len(all_items)
        for it in items:
            all_items[it["id"]] = it
        gained = len(all_items) - before
        moved = await cdp.ev(SCROLL)
        if gained == 0:
            stagnant += 1
        else:
            stagnant = 0
        if stagnant >= 6:
            break
        await asyncio.sleep(1.6)

    data = list(all_items.values())
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print("tong item:", len(data), "-> ", out_path)
    await cdp.ws.close()


asyncio.run(main())
