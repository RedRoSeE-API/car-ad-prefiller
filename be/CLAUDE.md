# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Two-script Python toolkit for migrating car listings from the Korean marketplace (encar.com) to the Bulgarian marketplace (mobile.bg):

1. **`encar-scraper-with-text.py`** — scrapes car details, photos, and options from `fem.encar.com`
2. **`mobile_bg_poster.py`** — auto-fills a Mobile.bg listing form using the scraped data + Claude AI

## Running the Scripts

```bash
# Activate virtual environment first
source .venv/bin/activate

# Step 1: Scrape a car by ID or URL
python encar-scraper-with-text.py <car_id_or_url> [output_folder]
# e.g.
python encar-scraper-with-text.py 41731248 car_images
python encar-scraper-with-text.py https://fem.encar.com/cars/detail/41731248 car_images

# Step 2: Post to Mobile.bg (reads from the scraped folder)
python mobile_bg_poster.py car_images/<car_id> [--price <eur_price>]
# e.g.
python mobile_bg_poster.py car_images/41550286 --price 8000
```

No tests, no build step, no linting setup.

## Architecture

**Data flow:**
```
encar.com  →  encar-scraper-with-text.py  →  car_images/{id}/
                                                ├── details.txt
                                                ├── options.txt
                                                ├── OUTER/  (exterior photos)
                                                ├── INNER/  (interior photos)
                                                └── OPTION/ (detail photos)
                        ↓
mobile_bg_poster.py  →  Claude API (field mapping + Bulgarian description)
                     →  Playwright browser  →  Mobile.bg listing form
```

**Key behaviors:**
- Scraper fetches car data from `__PRELOADED_STATE__` JSON embedded in the page, plus Playwright for options
- Poster calls Claude Sonnet to translate/map Korean spec fields to Bulgarian marketplace values (brand in Cyrillic, body type, fuel, etc.) and generate a Bulgarian-language description
- Mobile.bg browser session persists in `~/.mobilebg_session` to avoid re-login
- Form filling uses multiple fallback CSS selectors per field; missing fields print `[WARN]` for manual handling
- Poster pauses before final submit for user review

## Configuration Constants

**encar-scraper-with-text.py** (lines 10–16):
- `DELAY` — seconds between photo downloads
- `DOWNLOAD_BY_TYPE` — organizes photos into OUTER/INNER/OPTION subdirectories
- `SAVE_TEXT`, `TRANSLATE` — save text files and enable Korean→English translation

**mobile_bg_poster.py** (lines 26–30):
- `BROWSER_PROFILE_DIR` — path to persistent Playwright browser profile
- `HEADLESS` — set to `True` to run browser invisibly
- KRW→EUR conversion: hardcoded ~1550 KRW/EUR in `get_claude_mapping()`

## Dependencies

Python 3.14.3 via `.venv`. Key packages:
- `anthropic` — Claude API (used in `mobile_bg_poster.py`)
- `playwright` — browser automation (both scripts)
- `requests` + `beautifulsoup4` — HTTP and HTML parsing
- `deep_translator` — Korean→English translation

To install Playwright browsers if needed:
```bash
playwright install chromium
```
