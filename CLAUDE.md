# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Two-script Python toolkit that automates migrating car listings from the Korean marketplace (encar.com) to the Bulgarian marketplace (mobile.bg). The pipeline is: scrape → AI mapping → browser form fill.

All active code lives in `be/`. See `be/CLAUDE.md` for detailed documentation.

## Running the Scripts

```bash
cd be/
source .venv/bin/activate
export ANTHROPIC_API_KEY=sk-ant-...   # required for Step 2

# Step 1: Scrape a car listing from encar.com
python encar-scraper-with-text.py <car_id_or_url> [output_folder]
# e.g. python encar-scraper-with-text.py 41731248 car_images

# Step 2: Auto-fill and post to Mobile.bg
python mobile_bg_poster.py car_images/<car_id> [--price <eur_price>]
# e.g. python mobile_bg_poster.py car_images/41550286 --price 8000
```

First run of Step 2 requires a manual Mobile.bg login; the session is then persisted at `~/.mobilebg_session`.

## Architecture

```
encar.com
  └─► encar-scraper-with-text.py  (requests + BeautifulSoup + Playwright)
        ├── Extracts __PRELOADED_STATE__ JSON from page for car specs
        ├── Uses Playwright to scrape the options page
        ├── Translates Korean → English (deep_translator / GoogleTranslator)
        └── Downloads photos categorized by type
  └─► car_images/{id}/
        ├── details.txt   (car specs in English)
        ├── options.txt   (feature checklist)
        ├── OUTER/        (exterior photos)
        ├── INNER/        (interior photos)
        └── OPTION/       (detail photos)

  └─► mobile_bg_poster.py  (Claude API + Playwright)
        ├── Calls Claude Sonnet 4.6 to:
        │     • Map Korean specs → Bulgarian Mobile.bg form values
        │     • Convert KRW → EUR (~1550 KRW/EUR)
        │     • Generate 3–5 sentence Bulgarian-language description
        ├── Fills all Mobile.bg form fields via Playwright
        ├── Uploads images (OUTER → INNER → OPTION order)
        └── Pauses before final publish for user review
```

## Key Behaviors to Know

- **Field mapping via Claude:** `get_claude_mapping()` in `mobile_bg_poster.py` is the core AI call. It returns a JSON object with exact Bulgarian form values (brand, model, fuel, body type, color in Cyrillic, region, price, description). Prompt and expected JSON structure are defined inline in that function.
- **Region handling:** Selecting a region on the Mobile.bg form triggers a page reload; the script waits and re-fills fields after reload.
- **Warn-don't-crash:** Missing/unmatched form fields print `[WARN]` rather than raising exceptions, leaving manual correction for the user.
- **KRW→EUR conversion:** Hardcoded in `get_claude_mapping()` prompt; override with `--price` flag to skip conversion.
- **Image upload:** Uses the `plupload` file input inside `div#imgUpload`; upload order determines listing photo order.

## Configuration

Top-of-file constants in each script:

**`encar-scraper-with-text.py`** (lines 10–16): `DELAY`, `FULL_RES`, `DOWNLOAD_BY_TYPE`, `SAVE_TEXT`, `TRANSLATE`

**`mobile_bg_poster.py`** (lines 26–33): `BROWSER_PROFILE_DIR`, `MOBILE_BG_URL`, `HEADLESS`, `PHONE_NUMBER`, `CITY`, `SALE_TYPE`

## Dependencies

Python 3.14 via `be/.venv`. No `requirements.txt` — packages are installed directly into the venv.

Key packages: `anthropic`, `playwright`, `requests`, `beautifulsoup4`, `deep_translator`

```bash
# If Playwright browsers are missing:
playwright install chromium
```
