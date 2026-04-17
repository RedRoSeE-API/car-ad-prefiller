# Plan: Chrome Extension + Flask Backend for Encar → Mobile.bg

## Context

The project has two CLI scripts that must be run sequentially. The goal is to replace the CLI workflow with a Chrome extension that:
- Auto-detects car ID from the current encar.com tab URL
- Streams live log output into the popup
- Shows a "Continue ▶" button whenever the poster script blocks on `input()` (manual steps)

## Architecture

```
Chrome Extension (popup) ──fetch──▶ server.py (Flask :5001)
                                         │
                              ┌──────────┴──────────┐
                              │ subprocess (Popen)  │
                              │  encar-scraper.py   │
                              │  mobile_bg_poster.py│
                              └─────────────────────┘
```

- Extension reads car ID from tab URL, shows log output via SSE, sends `\n` to subprocess stdin for pauses
- Flask server manages jobs: start subprocess → background thread reads stdout → SSE streams lines
- Both scripts run unchanged; only subprocess wrapping added

## Files to Create (none modified)

```
proj/
  server.py                  ← Flask backend
  extension/
    manifest.json
    popup.html
    popup.js
    popup.css
```

---

## server.py

**Dependencies:** `flask`, `flask-cors` (install into `.venv`)

**Subprocess command:** `[".venv/bin/python", "-u", "<script>", ...]`
- `-u` flag: forces unbuffered stdout so lines stream in real time (not in 8KB chunks)
- `stdin=PIPE, stdout=PIPE, stderr=STDOUT` (merge stderr)
- `cwd=BASE_DIR` so relative paths like `car_images/` work

**Job store:** in-memory dict `{job_id: {proc, status, lines[], queue}}`
- Background thread per job reads subprocess stdout, appends to `lines` and puts in `queue`
- `queue` is a wake signal; `lines` is the single source of truth for SSE replay

**Endpoints:**
- `POST /api/scrape` — `{car_id, output_folder}` → starts scraper, returns `{job_id}`
- `POST /api/post` — `{folder, price?}` → starts poster, returns `{job_id}`
- `GET /api/jobs/<id>/stream` — SSE: replays `lines[offset:]`, polls queue as wake signal, sends `event: done` on finish
- `POST /api/jobs/<id>/continue` — writes `b"\n"` to `proc.stdin`
- Port **5001** (5000 is taken by macOS AirPlay Receiver)

**SSE generator pattern (avoids duplicate delivery):**
```python
def generate():
    offset = 0
    while True:
        with jobs_lock:
            new_lines = job["lines"][offset:]
            offset += len(new_lines)
            is_done = job["status"] in ("done","error") and not new_lines
        for line in new_lines:
            yield f"data: {line}\n\n"
        if is_done:
            yield "event: done\ndata: \n\n"; break
        try:
            job["queue"].get(timeout=1)   # wake signal
        except queue.Empty:
            yield ": heartbeat\n\n"       # keep connection alive
```

---

## extension/manifest.json

Manifest V3:
- `permissions`: `["activeTab", "scripting"]` — to read current tab URL
- `host_permissions`: `["http://127.0.0.1:5001/*"]` — required for fetch() to localhost
- Popup: `popup.html`

---

## extension/popup.html + popup.css

Simple two-section form:
1. **Scrape section:** Car ID input (auto-filled), output folder input, Scrape button
2. **Post section:** Folder path input (auto-filled after scrape), EUR price input, Post button
3. **Log area:** 200px scrollable monospace div, live output
4. **Controls:** Status badge + "Continue ▶" button (hidden until pause detected)

CSS: dark theme, color-coded log lines (`[WARN]`=orange, `[ERROR]`=red, pause lines=bold orange)

---

## extension/popup.js

**Auto-fill car ID:**
```js
chrome.tabs.query({active:true,currentWindow:true}, tabs => {
  const match = tabs[0]?.url?.match(/\/cars\/detail\/(\d+)/);
  if (match) carIdInput.value = match[1];
});
```

**State machine:** `idle → scraping → scrape_done → posting → paused → done/error`

**SSE connection:** `new EventSource(...)` — `onmessage` appends lines; `addEventListener("done", ...)` marks phase complete

**Pause detection:** Any log line containing `"press enter"` (case-insensitive) → show Continue button, set status to "paused"
- All 6 `input()` sites in `mobile_bg_poster.py` print messages containing "press enter" ✓

**Continue button:** `POST /api/jobs/<id>/continue` → hides button, resumes status badge to "running"

**After scrape completes:** auto-fills post folder as `{output_folder}/{car_id}`, enables Post button

---

## Install & Run

```bash
# 1. Install server deps
cd /path/to/proj && source .venv/bin/activate
pip install flask flask-cors

# 2. Start server
.venv/bin/python server.py

# 3. Load extension in Chrome
# chrome://extensions/ → Developer mode → Load unpacked → select extension/ folder
```

---

## Verification

1. Start server, confirm `http://127.0.0.1:5001` responds
2. Navigate to `https://fem.encar.com/cars/detail/41731248` → open popup → car ID auto-fills
3. Click Scrape → logs stream live → folder auto-fills in post section
4. Click Post → logs stream; Continue button appears at each `input()` pause
5. Click Continue at each pause; listing publishes after final confirm
