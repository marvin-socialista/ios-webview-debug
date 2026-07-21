---
name: ios-webview-debug
description: Debug a live app running on a physical iOS device over USB - the same feed as Safari > Develop > <device> > Web Inspector. Pull console logs, evaluate JS, read localStorage/state, and list inspectable pages from any Capacitor/WKWebView or Safari app. Use when asked to debug, inspect, pull logs from, or read state out of an app on a connected iPhone/iPad (e.g. the WAIF app). Also starts a real Chrome DevTools (CDP) server for the device.
---

# iOS WebView remote debugging (physical device, over USB)

Programmatic access to the WebKit remote-inspector protocol on a connected
iPhone/iPad. This is the same channel Safari uses under
**Ontwikkel / Develop > <device> > Web Inspector**. It lets Claude read console
logs, evaluate JS, and dump app state from a WKWebView (Capacitor apps like
WAIF) or Safari, without the Safari GUI.

Backed by `pymobiledevice3` (already installed at `~/.local/bin/pymobiledevice3`).
No Xcode, no jailbreak, no sudo tunnel needed on the tested setup (iOS 26.x over USB).

## Prerequisites (verify first)

1. Device connected via USB and trusted. Check:
   `idevice_id -l`   (should print a UDID). On first connect tap **Trust This Computer** on the device.
2. On the device (one-time), enable Web Inspector:
   - iOS 17 and earlier: **Settings > Safari > (scroll down) Advanced > Web Inspector = ON**
   - iOS 18 / 26 and later: **Settings > Apps > Safari > Advanced > Web Inspector = ON**
   - For `--automation` flows only, also enable **Remote Automation** in that same Advanced menu.
3. Optional (Safari GUI only, not needed for the CLI): on the Mac, **Safari > Settings > Advanced >
   Show features for web developers** enables the **Develop** menu, where the device appears.
4. **Device must be unlocked** while inspecting, or pages won't enumerate.
5. The app whose WebView you want must be **running in the foreground** on the device.

## Fast path - list what's inspectable

```bash
python3 ~/.claude/skills/ios-webview-debug/scripts/webview.py list
```
Prints each inspectable page, e.g.:
`com.waif.app  pid=6872  type=WIRTypeWebPage  url=capacitor://localhost`

If empty: unlock the phone, foreground the app, confirm Web Inspector is ON.

## Evaluate JS / read app state

```bash
# With no selector the first inspectable page is used. Narrow with --match or --bundle.
python3 ~/.claude/skills/ios-webview-debug/scripts/webview.py eval \
  "JSON.stringify({href:location.href,title:document.title,lsKeys:Object.keys(localStorage)})"

python3 ~/.claude/skills/ios-webview-debug/scripts/webview.py eval \
  "localStorage.getItem('auth_token')" --bundle com.example.app

# Longer scripts from a file:
python3 ~/.claude/skills/ios-webview-debug/scripts/webview.py eval-file /tmp/probe.js
```
Return values come back JSON-encoded. Wrap objects in `JSON.stringify(...)` for
readable output. `eval` runs in the page's real JS context - it can read Redux/
Zustand stores, IndexedDB (via async - await it), DOM, etc.

## Click buttons / tabs / links

```bash
# By visible text (exact match first, then case-insensitive substring):
python3 ~/.claude/skills/ios-webview-debug/scripts/webview.py click "Agenda"
# By CSS selector:
python3 ~/.claude/skills/ios-webview-debug/scripts/webview.py click "button[aria-label='Settings']"
```
Returns `clicked: <label>` or `not found: <target>`. It scrolls the element
into view and fires a real `.click()` in the page. Verify navigation with a
follow-up `eval "location.pathname"`.

## Actions & capabilities (all via the page's real JS context)

`eval` runs in the live app context, so anything the app's own JS can do, you
can do. The `click` command is a convenience wrapper; everything below is plain
`eval` (wrap object results in `JSON.stringify(...)`).

**Read / inspect**
- DOM: `document.querySelectorAll(...)`, `.innerText`, attributes, `getComputedStyle(el)`
- Current route: `location.pathname`, `location.hash`, `document.title`
- Storage: `Object.keys(localStorage)`, `localStorage.getItem('k')`, `sessionStorage`, `document.cookie`
- App state: read anything hung off `window` (stores, flags, globals)
- Async data: `eval` an `await`-ed expression, e.g. IndexedDB / fetch (returns a Promise value)
- Perf/network timing: `performance.getEntriesByType('resource')`
- Live console stream: the `logs` command below

**Interact / drive the UI**
- Click / tap: `el.click()` (or the `click` command)
- Fill a text input and notify the framework:
  `var i=document.querySelector('input[name=title]'); i.value='Test'; i.dispatchEvent(new Event('input',{bubbles:true}));`
- Checkbox / radio: set `.checked=true` then dispatch a `change` event
- Select dropdown: set `.value` then dispatch `change`
- Submit a form: `form.requestSubmit()` (or click its submit button)
- Keyboard: `el.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}))`
- Pointer events (when `.click()` isn't enough): dispatch `pointerdown`/`pointerup`/`click`
- Focus / blur / scroll: `el.focus()`, `el.scrollIntoView({block:'center'})`, `window.scrollTo(...)`
- Navigate: click a tab/link, or call the app's own router if exposed on `window`
- Invoke app functions directly if the app exposes them on `window`

**What it canNOT do**
- No native-OS gestures outside the WebView (native alerts, the iOS keyboard,
  system dialogs, other apps). It's scoped to the WebView's DOM/JS.
- For real WebDriver-style native automation, `pymobiledevice3 webinspector shell
  --automation` exists but needs **Remote Automation** enabled on the device.

**Visual confirmation (complementary, not part of this protocol)**
- Screenshot the whole device over USB:
  `pymobiledevice3 developer dvt screenshot /tmp/shot.png --userspace`

## Tail console logs (console.log/info/warn/error)

```bash
python3 ~/.claude/skills/ios-webview-debug/scripts/webview.py logs --seconds 20
```
Streams live console output while you interact with the app on the device.
Levels map to `[INFO]/[ERROR]/[DEBUG]/[WARNING]`.

## Real Chrome DevTools GUI (CDP server)

The built-in `pymobiledevice3 webinspector cdp` is broken in 9.34.0 (two bugs:
`uvicorn.run()` inside a running event loop, and `/json` missing an `await`).
Use the fixed launcher instead:

```bash
python3 ~/.claude/skills/ios-webview-debug/scripts/cdp.py            # defaults 127.0.0.1:9222
# then in Chrome: chrome://inspect/#devices  (Configure... -> add 127.0.0.1:9222)
# or list targets: curl http://127.0.0.1:9222/json
```
Keep the process running while you debug; Ctrl-C to stop.

## Targeting / options (both scripts)

- `--udid <UDID>`   pick a specific device (default: first connected)
- `--match <sub>`   substring matched against bundle id / url / app name (default: first page)
- `--bundle <id>`   exact bundle id, e.g. `com.example.app` (overrides `--match`)

## Gotchas

- **One inspector session at a time per page.** Running `eval` and `logs`
  against the same page concurrently deadlocks. Run them sequentially.
- Device **must stay unlocked and the app foregrounded** during a session.
- A Capacitor app's WebView origin is usually `capacitor://localhost` - that's the page you want.
- User agent reports the WebKit/iOS version (e.g. iPhone OS 18_7) even though the
  OS is newer; that's the WKWebView engine string, not a bug.
- iOS 17+ *may* eventually require the RemoteXPC tunnel
  (`sudo pymobiledevice3 remote tunneld`); not needed as of iOS 26.5.2 over USB.
- These scripts are read/eval tools; they change device state only if your JS does.
