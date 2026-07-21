#!/usr/bin/env python3
"""
Drive an iOS WKWebView / Safari page over the WebKit remote-inspector
protocol (the same feed Safari > Develop > <device> uses), via pymobiledevice3.

Works over plain USB against a physical device. No sudo tunnel is needed for
webinspectord on the tested setup (iOS 26.x); if a future iOS requires the
RemoteXPC tunnel, run `sudo pymobiledevice3 remote tunneld` first.

Requirements on the DEVICE (one-time):
  Settings > Apps > Safari > Advanced > Web Inspector = ON
  (For --automation only: also enable Remote Automation in the same menu.)

Commands:
  list                          List inspectable pages (app + url).
  eval  "<js expr>"             Evaluate a JS expression, print JSON result.
  logs  [--seconds N]           Tail console.log/warn/error from the page.
  eval-file <path>              Evaluate the JS in a file.

Page selection (default: first page whose bundle or url matches --match):
  --match <substr>   substring matched against bundle id OR page url (default: waif)
  --bundle <id>      exact bundle id, e.g. com.waif.app
  --udid <udid>      target a specific device (default: first connected)

Examples:
  webview.py list
  webview.py eval "JSON.stringify(Object.keys(localStorage))"
  webview.py logs --seconds 20
  webview.py eval "document.title" --bundle com.waif.app
"""
import argparse
import asyncio
import json
import logging
import sys

from pymobiledevice3.lockdown import create_using_usbmux
from pymobiledevice3.services.webinspector import WebinspectorService


async def open_service(udid):
    lockdown = await create_using_usbmux(serial=udid)
    inspector = WebinspectorService(lockdown=lockdown)
    await inspector.connect()
    return inspector


async def pick_page(inspector, match, bundle, timeout=3.0):
    pages = await inspector.get_open_application_pages(timeout=timeout)
    if bundle:
        pages = [p for p in pages if p.application.bundle == bundle]
    elif match:
        m = match.lower()
        pages = [
            p for p in pages
            if m in (p.application.bundle or "").lower()
            or m in (p.page.web_url or "").lower()
            or m in (p.application.name or "").lower()
        ]
    if not pages:
        return None
    if len(pages) > 1 and not bundle:
        print(f"# {len(pages)} pages matched; using the first "
              f"({pages[0].application.bundle}). Narrow with --bundle/--match.",
              file=sys.stderr)
    return pages[0]


async def cmd_list(args):
    inspector = await open_service(args.udid)
    try:
        async with inspector:
            pages = await inspector.get_open_application_pages(timeout=3.0)
            if not pages:
                print("No inspectable pages. Unlock the device and confirm "
                      "Web Inspector is enabled in Safari settings.", file=sys.stderr)
                return 2
            for p in pages:
                print(f"{p.application.bundle:28} pid={p.application.pid:<7} "
                      f"type={p.page.type_.value:14} url={p.page.web_url}")
    finally:
        await inspector.close()
    return 0


async def _with_session(args, use_console):
    inspector = await open_service(args.udid)
    page = await pick_page(inspector, args.match, args.bundle)
    if page is None:
        await inspector.close()
        print(f"No page matched (bundle={args.bundle!r} match={args.match!r}). "
              f"Run `list` to see what's available.", file=sys.stderr)
        return None, None
    session = await inspector.inspector_session(page.application, page.page)
    if use_console:
        await session.console_enable()
    await session.runtime_enable()
    return inspector, session


async def cmd_eval(args, expr):
    inspector, session = await _with_session(args, use_console=False)
    if session is None:
        return 2
    try:
        async with inspector:
            result = await session.runtime_evaluate(expr, return_by_value=True)
            try:
                print(json.dumps(result, indent=2, default=str))
            except TypeError:
                print(result)
    finally:
        await inspector.close()
    return 0


CLICK_JS = r"""(function(){
  var q = %s;
  var el = document.querySelector(q);
  if(!el){
    el = Array.from(document.querySelectorAll('button,a,[role=button],[role=tab],input,label'))
      .find(function(e){
        var t=(e.innerText||e.value||e.getAttribute('aria-label')||'').trim();
        return t===q || t.toLowerCase().indexOf(q.toLowerCase())>-1;
      });
  }
  if(!el) return 'not found: '+q;
  el.scrollIntoView({block:'center'});
  el.click();
  return 'clicked: '+((el.innerText||el.getAttribute('aria-label')||el.tagName)).trim().slice(0,40);
})()"""


async def cmd_click(args, target):
    # target may be a CSS selector or visible text (exact, else substring).
    return await cmd_eval(args, CLICK_JS % json.dumps(target))


async def cmd_logs(args):
    # Console messages are emitted through the 'webinspector.console' logger.
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
    clog = logging.getLogger("webinspector.console")
    clog.setLevel(logging.DEBUG)
    clog.addHandler(handler)
    clog.propagate = False

    inspector, session = await _with_session(args, use_console=True)
    if session is None:
        return 2
    try:
        async with inspector:
            print(f"# tailing console for {args.seconds}s "
                  f"(interact with the app now)...", file=sys.stderr)
            await asyncio.sleep(args.seconds)
    finally:
        await inspector.close()
    return 0


def main():
    ap = argparse.ArgumentParser(description="Drive an iOS WKWebView over the WebKit inspector protocol.")
    ap.add_argument("--udid", default=None, help="Device UDID (default: first connected)")
    ap.add_argument("--match", default=None, help="Substring for bundle/url/name (default: first page)")
    ap.add_argument("--bundle", default=None, help="Exact bundle id, e.g. com.waif.app")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list")
    pe = sub.add_parser("eval")
    pe.add_argument("expr")
    pf = sub.add_parser("eval-file")
    pf.add_argument("path")
    pc = sub.add_parser("click")
    pc.add_argument("target", help="CSS selector, or visible button/link text (exact, else substring)")
    pl = sub.add_parser("logs")
    pl.add_argument("--seconds", type=float, default=15.0)

    args = ap.parse_args()

    if args.cmd == "list":
        rc = asyncio.run(cmd_list(args))
    elif args.cmd == "eval":
        rc = asyncio.run(cmd_eval(args, args.expr))
    elif args.cmd == "eval-file":
        with open(args.path) as f:
            rc = asyncio.run(cmd_eval(args, f.read()))
    elif args.cmd == "click":
        rc = asyncio.run(cmd_click(args, args.target))
    elif args.cmd == "logs":
        rc = asyncio.run(cmd_logs(args))
    else:
        ap.print_help()
        rc = 1
    sys.exit(rc)


if __name__ == "__main__":
    main()
