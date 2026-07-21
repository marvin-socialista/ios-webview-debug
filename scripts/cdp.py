#!/usr/bin/env python3
"""
Start a real Chrome DevTools Protocol (CDP) server against an iOS WebView,
so you can attach Google Chrome's DevTools GUI (chrome://inspect) or any
CDP client library.

This replaces `pymobiledevice3 webinspector cdp`, which is broken in
pymobiledevice3 9.34.0 in two ways:
  1. `cdp()` runs under an already-running asyncio loop but calls
     `uvicorn.run()` (which calls `asyncio.run()`) -> RuntimeError.
     Fixed here by awaiting `uvicorn.Server(...).serve()` directly.
  2. The `/json` route calls `get_open_pages()` without awaiting it, so
     the target list comes back empty. Patched here to await it.

Usage:
  python3 cdp.py [--host 127.0.0.1] [--port 9222] [--udid UDID]

Then in Chrome open:  chrome://inspect/#devices  (Configure -> add 127.0.0.1:9222)
Or list targets:      curl http://127.0.0.1:9222/json
Stop with Ctrl-C.
"""
import argparse
import asyncio

import uvicorn
from pymobiledevice3.lockdown import create_using_usbmux
from pymobiledevice3.services.webinspector import WebinspectorService
from pymobiledevice3.services.web_protocol import cdp_server


async def _available_targets_fixed(_: str):
    # Same body as cdp_server.available_targets, but awaits get_open_pages()
    # and uses the actual bound host:port for the websocket URLs.
    inspector = cdp_server.app.state.inspector
    hostport = cdp_server.app.state.hostport
    await inspector.get_open_pages()
    targets = []
    for app_id in inspector.application_pages:
        for page_id, page in inspector.application_pages[app_id].items():
            if page.type_ != cdp_server.WirTypes.WEB_PAGE:
                continue
            ws = f"ws://{hostport}/devtools/page/{page_id}"
            targets.append({
                "id": page_id,
                "title": page.web_url or "",
                "type": "page",
                "url": page.web_url or "",
                "webSocketDebuggerUrl": ws,
                "devtoolsFrontendUrl": f"/devtools/inspector.html?{ws}",
            })
    return targets


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=9222)
    ap.add_argument("--udid", default=None)
    args = ap.parse_args()

    lockdown = await create_using_usbmux(serial=args.udid)
    cdp_server.app.state.inspector = WebinspectorService(lockdown=lockdown)
    cdp_server.app.state.hostport = f"{args.host}:{args.port}"

    # Patch the buggy /json route (missing await) by removing the original
    # and registering a corrected handler in its place.
    cdp_server.app.router.routes = [
        r for r in cdp_server.app.router.routes
        if getattr(r, "path", None) != "/json{_:path}"
    ]
    cdp_server.app.add_api_route("/json{_:path}", _available_targets_fixed, methods=["GET"])

    config = uvicorn.Config(
        cdp_server.app,
        host=args.host,
        port=args.port,
        ws_ping_timeout=None,
        ws="wsproto",
        loop="asyncio",
        log_level="warning",
    )
    server = uvicorn.Server(config)
    print(f"CDP server on http://{args.host}:{args.port}  "
          f"(targets: /json ; Chrome: chrome://inspect). Ctrl-C to stop.")
    await server.serve()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
