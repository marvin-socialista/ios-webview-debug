# ios-webview-debug

**Remote-debug a live iOS app from your terminal, over USB, no Xcode.**

This is Safari's **Develop → *device* → Web Inspector** turned into a scriptable
CLI. Point it at an iPhone/iPad connected by cable and you can list the app's
web pages, stream its `console.log` output, evaluate JavaScript in the running
page, read its `localStorage`/state, and even click buttons and drive the UI, all
from the command line or from an AI agent.

It works against any **WKWebView / Capacitor / Cordova / Ionic app** and against
**Safari** itself. Built and tested against a production Capacitor app on a
physical device.

> Why? Safari's Web Inspector is a GUI you have to click through by hand. This
> exposes the *same underlying WebKit inspector protocol* as plain commands, so
> you can grep logs, script repro steps, run it in CI, or hand it to a coding
> agent (Claude Code, etc.) to debug on-device behavior the simulator can't
> reproduce.

<a href="https://buymeacoffee.com/socialista"><img src="https://img.shields.io/badge/Buy%20me%20a%20coffee-%E2%98%95-yellow" alt="Buy me a coffee"></a>

---

## Requirements

- **macOS.** Developed and tested on macOS (Apple Silicon). The iPhone/iPad
  connects over USB via `usbmuxd`, which ships with macOS.
- **Python 3.9+** (3.12 recommended).
- **A physical iPhone/iPad connected by USB** and trusted ("Trust This Computer").
- On the device: **Settings → Apps → Safari → Advanced → Web Inspector = ON.**
- The device must be **unlocked** and the target app **in the foreground** while
  you inspect.

This is a **development tool for your own device and your own app.** It cannot
reach a device it isn't physically plugged into.

---

## Enable it (one-time setup)

### 1. Enable Web Inspector on the iPhone/iPad

This is the **only toggle the CLI actually needs.**

- **iOS 17 and earlier:** open **Settings → Safari**, scroll to the bottom, tap
  **Advanced**, and turn on **Web Inspector**.
- **iOS 18 / 26 and later:** open **Settings → Apps → Safari → Advanced**, and
  turn on **Web Inspector**.

Then plug the device into the Mac with a cable and, when prompted, tap
**Trust This Computer** and enter your passcode.

> Optional, only for WebDriver-style native automation (`--automation`): in the
> same **Advanced** menu also enable **Remote Automation**.

### 2. (Optional) Enable Safari's Develop menu on the Mac

You don't need this for the CLI, it's only if you *also* want to use Safari's
built-in Web Inspector GUI (**Develop → *your iPhone* → *page***).

1. Open **Safari → Settings…** (⌘,) → **Advanced** tab.
2. Tick **Show features for web developers** (older macOS: **Show Develop menu
   in menu bar**).
3. A **Develop** menu appears in Safari's menu bar. With the device connected
   and unlocked, your iPhone/iPad and its inspectable pages show up there.

### 3. Confirm the Mac sees the device

```bash
python3 -m pymobiledevice3 usbmux list      # or: idevice_id -l
```

You should see your device's UDID. If not, re-plug the cable and re-tap
**Trust**.

---

## Install

```bash
git clone https://github.com/marvin-socialista/ios-webview-debug.git
cd ios-webview-debug
pip install -r requirements.txt
```

Verify your device is visible:

```bash
python3 -m pymobiledevice3 usbmux list      # or: idevice_id -l
```

---

## Quick start

```bash
cd scripts

# 1. What web pages are inspectable right now?
python3 webview.py list
#   com.example.app   pid=6872   type=WIRTypeWebPage   url=capacitor://localhost

# 2. Read something out of the running app
python3 webview.py eval "JSON.stringify({url:location.href, title:document.title, keys:Object.keys(localStorage)})"

# 3. Tail the app's console live while you tap around
python3 webview.py logs --seconds 20

# 4. Click a button / tab by its visible text
python3 webview.py click "Settings"

# 5. Open real Chrome DevTools against the device
python3 cdp.py            # then visit chrome://inspect  (add 127.0.0.1:9222)
```

---

## Commands

All commands accept `--bundle <id>` (exact bundle id), `--match <substr>`
(matches bundle / url / app name), and `--udid <udid>` (pick a device). With no
selector, the first inspectable web page is used.

### `list`
List every inspectable page (app bundle, pid, type, URL).

### `eval "<js>"`  /  `eval-file <path>`
Evaluate a JavaScript expression in the page's **real** context and print the
result as JSON. Wrap objects in `JSON.stringify(...)`. You can `await` async
expressions (IndexedDB, `fetch`, etc.).

```bash
python3 webview.py eval "localStorage.getItem('auth_token')"
python3 webview.py eval "document.querySelectorAll('.item').length"
python3 webview.py eval-file ./repro.js
```

### `click "<text-or-css>"`
Click a button, tab, or link. Tries a CSS selector first, then matches visible
text (exact, then case-insensitive substring). Scrolls into view and fires a
real `.click()`.

```bash
python3 webview.py click "Agenda"
python3 webview.py click "button[aria-label='Close']"
```

### `logs [--seconds N]`
Stream `console.log/info/warn/error` from the page (default 15s). Interact with
the app on the device while it runs.

### `cdp.py [--host H] [--port P]`
Start a **Chrome DevTools Protocol** server so you can attach the full Chrome
DevTools GUI (`chrome://inspect`) or any CDP client library. Ctrl-C to stop.

---

## What you can do (it's the whole page context)

Because `eval` runs in the live app, anything the app's own JS can do, you can do:

**Read / inspect**
- DOM, text, attributes, computed styles
- Route: `location.pathname` / `location.hash`
- Storage: `localStorage`, `sessionStorage`, `document.cookie`
- App state: anything on `window` (Redux/Zustand/globals)
- Async: `await`-ed IndexedDB / `fetch`
- `performance.getEntriesByType('resource')` for network timing

**Drive the UI**
- Click / tap (`click` command or `el.click()`)
- Fill inputs: set `.value`, then `dispatchEvent(new Event('input',{bubbles:true}))`
- Checkboxes / selects: set state, dispatch `change`
- Submit forms: `form.requestSubmit()`
- Keyboard: dispatch `KeyboardEvent`
- Focus / scroll / navigate

**Not possible** (scoped to the WebView's DOM/JS):
- Native-OS gestures, native alerts, the iOS keyboard, other apps. For real
  WebDriver-style native automation, `pymobiledevice3 webinspector shell
  --automation` exists but needs **Remote Automation** enabled on the device.

For a visual check, screenshot the whole device over USB:

```bash
pymobiledevice3 developer dvt screenshot shot.png --userspace
```

---

## Use it with Claude Code / AI agents

This repo ships a [`SKILL.md`](SKILL.md) so it drops straight into
[Claude Code](https://claude.com/claude-code) as a skill:

```bash
cp -R . ~/.claude/skills/ios-webview-debug
```

Then just ask your agent things like *"pull the console logs off my phone"* or
*"read the auth token out of the app on my device and tell me why login fails"*
and it will run these commands for you.

---

## How it works

iOS exposes a service called **`webinspectord`** over the USB (`usbmuxd`)
connection. It speaks the **WebKit Remote Inspector protocol**, the exact
channel Safari's Web Inspector uses. This project drives that service through
[`pymobiledevice3`](https://github.com/doronz88/pymobiledevice3):

1. `create_using_usbmux()` opens a lockdown connection to the device over USB.
2. `WebinspectorService` connects to `webinspectord` and enumerates apps + pages.
3. For a chosen page we open an `InspectorSession` and enable the `Runtime` and
   `Console` domains, then:
   - `Runtime.evaluate` powers `eval` / `click`,
   - `Console.messageAdded` events (surfaced on the `webinspector.console`
     Python logger) power `logs`.

No developer tunnel or `sudo` is required for `webinspectord` on the tested
setup (iOS 26.x over USB).

### Fixes this project ships

The upstream `pymobiledevice3` CLI (v9.34.0) has a couple of rough edges that
this project works around so everything Just Works:

- **`webinspector cdp` is broken two ways.** It calls `uvicorn.run()` from
  inside an already-running asyncio loop (`RuntimeError: asyncio.run() cannot be
  called from a running event loop`), and its `/json` route calls
  `get_open_pages()` **without awaiting it**, so the target list comes back
  empty. [`scripts/cdp.py`](scripts/cdp.py) replaces the command: it awaits
  `uvicorn.Server(...).serve()` directly and registers a corrected `/json`
  handler (also fixing the WebSocket URLs to use the actual bound port).
- **`create_using_usbmux()` is a coroutine** in this version and must be
  `await`ed; the driver in [`scripts/webview.py`](scripts/webview.py) does that.
- **The interactive `js-shell` can't be scripted** (it's a REPL). This project
  drives `InspectorSession` directly instead, so every command is
  non-interactive and pipeable.

---

## Gotchas & troubleshooting

- **One inspector session per page at a time.** Running `eval` and `logs`
  against the same page *simultaneously* deadlocks. Run them sequentially.
- **`list` shows nothing** → unlock the device, foreground the app, and confirm
  *Safari → Advanced → Web Inspector* is ON.
- **Device not found** → re-plug the cable, tap **Trust**, and check
  `idevice_id -l`.
- The user-agent string may report an older iOS/WebKit version than the OS,
  that's the WKWebView engine string, not a bug.
- A future iOS *might* require the RemoteXPC tunnel
  (`sudo pymobiledevice3 remote tunneld`); it was **not** needed as of iOS 26.5.2.

---

## License

MIT © Marvin Visser. See [LICENSE](LICENSE).

## Support

If this saved you time, you can [**buy me a coffee ☕**](https://buymeacoffee.com/socialista).
