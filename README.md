# encar → mobile.bg Auto-Poster

A tool that automates migrating car listings from the Korean marketplace **[encar.com](https://fem.encar.com)** to the Bulgarian marketplace **[mobile.bg](https://www.mobile.bg)** — controlled via a Chrome extension with a live log panel.

**Pipeline:** scrape encar.com → AI field mapping via Claude → browser form fill on mobile.bg

---

## How It Works

```
encar.com
    └── encar-scraper-with-text.py
          ├── Extracts car specs from embedded JSON (__PRELOADED_STATE__)
          ├── Scrapes options checklist via Playwright
          ├── Translates Korean → English
          └── Downloads photos by category (exterior / interior / detail)
    └── car_images/{car_id}/
          ├── details.txt
          ├── options.txt
          ├── OUTER/   (exterior photos)
          ├── INNER/   (interior photos)
          └── OPTION/  (detail photos)
    └── mobile_bg_poster.py
          ├── Sends specs to Claude Sonnet — maps Korean fields to Bulgarian
          │     form values (brand, model, body type, fuel, color in Cyrillic)
          ├── Converts KRW → EUR (~1550 KRW/EUR) or accepts a manual price
          ├── Generates a 3–5 sentence Bulgarian-language description
          ├── Fills the Mobile.bg listing form via Playwright
          ├── Uploads photos in order: OUTER → INNER → OPTION
          └── Pauses before final publish for user review
```

---

## Requirements

- Python 3.14+
- An [Anthropic API key](https://console.anthropic.com/)
- Google Chrome
- Chromium (via Playwright)

### Install dependencies (one-time)

```bash
cd be/
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install anthropic playwright requests beautifulsoup4 deep_translator flask flask-cors
playwright install chromium
```

---

## Usage

### Recommended: Chrome Extension

The extension gives you a one-click UI directly in your browser with a live log panel — no terminal commands needed after the initial setup.

#### 1. Start the local server

The server bridges the extension to the Python scripts. Keep this terminal open while using the extension.

```bash
cd be/
source .venv/bin/activate
export ANTHROPIC_API_KEY=sk-ant-...

python server.py
```

The server listens on `http://127.0.0.1:5001`.

#### 2. Load the extension in Chrome

1. Open Chrome and go to `chrome://extensions`
2. Enable **Developer mode** (toggle in the top-right corner)
3. Click **Load unpacked**
4. Select the `chrome-extention/` folder from this repository
5. The **Encar → Mobile.bg** icon appears in your toolbar

#### 3. Scrape and post

1. Navigate to any car listing on `fem.encar.com` — the Car ID fills in automatically
2. Click the extension icon to open the popup
3. **Step 1 — Scrape:** confirm the Car ID and output folder, then click **Scrape**
4. **Step 2 — Post:** once scraping completes the Post section unlocks; optionally enter a price in EUR, then click **Post**
5. When the poster pauses for your review, click **Continue ▶** to finalise the submission

Log output appears live in the popup, colour-coded: `[WARN]` in yellow, `[ERROR]` in red, `[DONE]` in green.

> The extension requires the local server to be running. If not started, all requests will fail with a network error.

---

## Configuration

Edit the constants at the top of each script before running.

### `encar-scraper-with-text.py` (lines 10–16)

| Constant | Default | Description |
|---|---|---|
| `DELAY` | `0.3` | Seconds between photo downloads |
| `FULL_RES` | `True` | Download full-resolution images |
| `DOWNLOAD_BY_TYPE` | `True` | Organise photos into OUTER/INNER/OPTION subfolders |
| `SAVE_TEXT` | `True` | Save `details.txt` and `options.txt` |
| `TRANSLATE` | `True` | Translate Korean text to English |

### `mobile_bg_poster.py` (lines 26–33)

| Constant | Default | Description |
|---|---|---|
| `BROWSER_PROFILE_DIR` | `~/.mobilebg_session` | Persistent browser session path |
| `HEADLESS` | `False` | Set `True` to run the browser invisibly |
| `PHONE_NUMBER` | `"0887580371"` | Your Mobile.bg account phone number |
| `CITY` | `"гр. София"` | City shown on the listing |
| `SALE_TYPE` | `"1"` | `1` = Private sale, `2` = Price with VAT, `3` = Price without VAT |

> **KRW → EUR rate:** hardcoded at ~1550 KRW/EUR inside `get_claude_mapping()`. Use `--price` to override.

---

## Command-Line Usage (Alternative)

If you prefer the terminal over the extension, you can run the scripts directly.

### Step 1 — Scrape a listing from encar.com

```bash
cd be/
source .venv/bin/activate

python encar-scraper-with-text.py <car_id_or_url> [output_folder]
```

**Examples:**
```bash
python encar-scraper-with-text.py 41731248 car_images
python encar-scraper-with-text.py https://fem.encar.com/cars/detail/41731248 car_images
```

Output is saved to `car_images/<car_id>/`.

### Step 2 — Auto-fill and post to Mobile.bg

```bash
export ANTHROPIC_API_KEY=sk-ant-...

python mobile_bg_poster.py car_images/<car_id> [--price <eur_price>]
```

**Examples:**
```bash
python mobile_bg_poster.py car_images/41731248
python mobile_bg_poster.py car_images/41550286 --price 8000
```

- **First run:** a browser window opens for you to log in to Mobile.bg manually. The session is saved to `~/.mobilebg_session` and reused on subsequent runs.
- The script pauses before final submission so you can review the filled form.
- Missing or unmatched fields print `[WARN]` instead of crashing — fix them manually before submitting.

---

## Project Structure

```
car-ad-prefiller/
├── chrome-extention/
│   ├── manifest.json        # Extension manifest (Manifest V3)
│   ├── popup.html           # Extension UI
│   ├── popup.js             # Talks to the local Flask server
│   └── popup.css            # Styles
└── be/
    ├── server.py                    # Flask server (bridges extension ↔ scripts)
    ├── encar-scraper-with-text.py   # Step 1: scraper
    ├── mobile_bg_poster.py          # Step 2: AI mapper + form filler
    └── car_images/                  # Scraped output (git-ignored)
        └── {car_id}/
            ├── details.txt
            ├── options.txt
            ├── OUTER/
            ├── INNER/
            └── OPTION/
```

---

## Notes

- The Claude API is only used in Step 2 (`mobile_bg_poster.py`).
- The AI mapping prompt and expected JSON schema are defined inline in `get_claude_mapping()`.
- Region selection on Mobile.bg triggers a page reload; the script handles this automatically by re-filling fields after the reload.
- First run of the poster requires a manual Mobile.bg login; the session persists at `~/.mobilebg_session`.
