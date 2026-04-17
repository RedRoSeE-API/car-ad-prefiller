"""
mobile_bg_poster.py — Auto-fill a Mobile.bg car listing from scraped encar.com data.

Usage:
    python mobile_bg_poster.py car_images/41550286 [--price 8000]

Requirements:
    pip install anthropic playwright
    python -m playwright install chromium

Environment:
    ANTHROPIC_API_KEY=sk-ant-...
"""

import argparse
import asyncio
import json
import os
import re
import sys
from pathlib import Path

import anthropic
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeout

# ── Config ────────────────────────────────────────────────────────────────────

BROWSER_PROFILE_DIR = Path.home() / ".mobilebg_session"
MOBILE_BG_URL = "https://www.mobile.bg/pcgi/mobile.cgi?pubtype=1&act=1"
HEADLESS = False  # Set True to run without a visible browser
PHONE_NUMBER = "0888888888"  # Your Mobile.bg account phone number, e.g. "0887123456"
CITY = "гр. София"           # City where the car is located, e.g. "гр. Варна" or "гр. София"
SALE_TYPE = "1"     # "1"=Частна продажба | "2"=Цена с ДДС | "3"=Цена без ДДС

# ── Parsing ───────────────────────────────────────────────────────────────────

def parse_details(folder: Path) -> dict:
    """Parse details.txt into a flat dict."""
    details_file = folder / "details.txt"
    if not details_file.exists():
        sys.exit(f"[ERROR] details.txt not found in {folder}")

    data = {}
    for line in details_file.read_text(encoding="utf-8").splitlines():
        if "—" in line:
            continue  # separator lines
        if line.strip().startswith("="):
            continue
        match = re.match(r"\s{2,}(.+?)\s{2,}(.+)", line)
        if match:
            key = match.group(1).strip()
            value = match.group(2).strip()
            data[key] = value
    return data


def parse_options(folder: Path) -> list[str]:
    """Parse options.txt and return a list of present (✓) feature names in English."""
    options_file = folder / "options.txt"
    if not options_file.exists():
        return []
    present = []
    for line in options_file.read_text(encoding="utf-8").splitlines():
        if "✓" in line:
            feature = line.split("✓", 1)[1].strip()
            if feature:
                present.append(feature)
    return present


def collect_images(folder: Path) -> list[str]:
    """Return absolute image paths: OUTER first, then INNER, then OPTION."""
    images = []
    for subdir in ("OUTER", "INNER", "OPTION"):
        subpath = folder / subdir
        if subpath.exists():
            images.extend(sorted(str(p) for p in subpath.glob("*.jpg")))
    return images


# ── Claude mapping ────────────────────────────────────────────────────────────

def get_claude_mapping(car_data: dict, price_override: int | None, options: list[str]) -> dict:
    """Call Claude to map car data to Mobile.bg Bulgarian form fields."""
    client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

    car_data_text = "\n".join(f"  {k}: {v}" for k, v in car_data.items())
    options_text = "\n".join(f"  - {f}" for f in options) if options else "  (none)"
    price_note = (
        f"Use exactly {price_override} EUR for price_eur."
        if price_override
        else "Convert the KRW price to a reasonable EUR resale price (1 만원 = 10,000 KRW, rate ~1550 KRW/EUR)."
    )

    prompt = f"""You are helping list a car on Mobile.bg, the Bulgarian used car marketplace.

Here is the scraped car data (in English, originally from a Korean listing):
{car_data_text}

Your task: return a JSON object with these exact keys mapped to Bulgarian Mobile.bg form values:

{{
  "brand": "Brand name in Latin exactly as it appears on Mobile.bg (e.g. Hyundai, Kia, Toyota, BMW, Mercedes-Benz, SsangYong, Genesis). Do NOT use Cyrillic.",
  "model": "Model name in Latin as used on Mobile.bg (e.g. Grandeur, Sorento, Corolla, X5)",
  "year": "4-digit manufacture year string",
  "month": "Bulgarian manufacture month name, one of: януари | февруари | март | април | май | юни | юли | август | септември | октомври | ноември | декември",
  "fuel": "One of: Бензинов | Дизелов | Електрически | Хибриден | Plug-in хибрид | Газ | Водород",
  "transmission": "One of: Ръчна | Автоматична | Полуавтоматична",
  "displacement_cc": "Integer cc as string, no commas (e.g. 3342). Empty string if electric.",
  "horsepower_hp": "Engine power in horsepower as integer string (e.g. 180). Infer from Grade, Displacement, Fuel, or Model data. Empty string if unknown.",
  "mileage_km": "Integer km as string, no commas (e.g. 198592)",
  "color": "One of: Бял | Черен | Сив | Тъмно сив | Сребърен | Червен | Тъмно червен | Бордо | Синьо | Тъмно син | Зелен | Жълт | Оранжев | Кафяв | Бежов | Виолетов | Златист | Металик | Графит | Перла",
  "body_type": "One of: Ван | Джип | Кабрио | Комби | Купе | Миниван | Пикап | Седан | Хечбек",
  "region": "Bulgarian region value for Mobile.bg, one of: Благоевград | Бургас | Варна | Велико Търново | Видин | Враца | Габрово | Добрич | Кърджали | Кюстендил | Ловеч | Монтана | Пазарджик | Перник | Плевен | Пловдив | Разград | Русе | Силистра | Сливен | Смолян | София | Стара Загора | Търговище | Хасково | Шумен | Ямбол. Use София if unknown.",
  "price_eur": integer EUR price,
  "description": "A compelling 3-5 sentence Bulgarian listing description highlighting the car's strengths. Write in Bulgarian Cyrillic. Mention key specs, condition, and why this is a good buy. Do NOT include phone numbers.",
  "checkboxes": ["f38", "f40"]
}}

Also, the car has these features confirmed present (translated from Korean):
{options_text}

The Mobile.bg form has these checkboxes (field_name: Bulgarian label):
f35: GPS система за проследяване
f36: Автоматичен контрол на стабилността (ESC/AYC/ASC/TRC)
f37: Адаптивни предни светлини (AFL)
f38: Антиблокираща система (ABS)
f39: Въздушни възглавници - Задни
f40: Въздушни възглавници - Предни
f41: Въздушни възглавници - Странични
f42: Ел. разпределяне на спирачното усилие (EBD)
f44: Контрол на налягането на гумите (TPMS)
f45: Парктроник (PDC/Park Assist)
f46: Система ISOFIX
f47: Система за динамична устойчивост (DSA)
f48: Система за защита от пробуксуване (ASR/TCS/EDL)
f49: Система за изсушаване на накладките
f50: Система за контрол на дистанцията (Distronic/adaptive cruise)
f51: Система за контрол на спускането (HDC)
f52: Система за подпомагане на спирането (Brake Assist/BAS)
f53: Auto Start Stop function
f54: Bluetooth / handsfree система
f55: DVD, TV
f56: Steptronic, Tiptronic (paddle shift)
f57: USB, audio/video, IN/AUX изводи
f58: Адаптивно въздушно окачване (Airmatic/ECS)
f59: Безключово палене (smart key / keyless entry)
f60: Блокаж на диференциала
f61: Бордкомпютър
f62: Бързи / бавни скорости
f63: Датчик за светлина (auto light sensor)
f64: Ел. Огледала (electric folding mirrors)
f65: Ел. Стъкла (power windows)
f66: Ел. регулиране на окачването
f67: Ел. регулиране на седалките (electric seat adjustment)
f68: Ел. усилвател на волана (EPS)
f69: Климатик (standard A/C)
f70: Климатроник (automatic/dual-zone climate control)
f71: Мултифункционален волан (steering wheel controls)
f72: Навигация (navigation/GPS)
f73: Отопление на волана (heated steering wheel)
f74: Печка
f75: Подгряване на предното стъкло
f76: Подгряване на седалките (heated seats)
f77: Регулиране на волана (adjustable/power steering column)
f78: Сензор за дъжд (rain sensor)
f79: Серво усилвател на волана (power steering)
f80: Система за измиване на фаровете
f81: Темпомат (cruise control)
f82: Стерео уредба
f83: Термопомпа
f84: Хладилна жабка
f85: 4x4
f86: 7 места
f97: Напълно обслужен
f99: С регистрация
f100: Сервизна книжка
f102: 2(3) Врати
f103: 4(5) Врати
f104: LED фарове
f105: Ксенонови фарове (xenon/HID headlights)
f106: Лети джанти (alloy/aluminum wheels)
f107: Металик (metallic paint)
f108: Панорамен люк (panoramic roof)
f109: Рейлинг на покрива (roof rack)
f110: Спойлери
f111: Теглич
f112: Халогенни фарове
f113: Шибедах (sunroof)
f115: Аларма
f117: Каско
f119: Централно заключване (central lock / power door lock)
f120: Велурен салон
f122: Кожен салон (leather interior)

For the "checkboxes" key: return an array of field names (e.g. ["f38", "f40", "f44"]) that should be checked based on the car's confirmed features above. Only include checkboxes for features that are clearly present. Be conservative — only check what is definitely confirmed.

{price_note}

Return ONLY valid JSON, no markdown, no explanation."""

    print("[Claude] Generating field mapping and description...")
    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=2048,
        messages=[{"role": "user", "content": prompt}],
    )

    raw = message.content[0].text.strip()
    # Strip markdown code fences if present
    raw = re.sub(r"^```[a-z]*\n?", "", raw)
    raw = re.sub(r"\n?```$", "", raw)

    try:
        mapping = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"[ERROR] Claude returned invalid JSON: {e}")
        print("Raw response:", raw)
        sys.exit(1)

    print("[Claude] Mapping received:")
    for k, v in mapping.items():
        if k != "description":
            print(f"  {k}: {v}")
    print(f"  description: {mapping.get('description', '')[:80]}...")
    return mapping


# ── Playwright helpers ────────────────────────────────────────────────────────

async def safe_select(page, selector: str, value: str, label: str):
    """Try to select a dropdown option by visible text, warn if not found."""
    try:
        await page.wait_for_selector(selector, timeout=5000)
        options = await page.eval_on_selector_all(
            f"{selector} option",
            "els => els.map(e => ({value: e.value, text: e.textContent.trim()}))"
        )
        match = next((o for o in options if value.lower() in o["text"].lower()), None)
        if match:
            await page.select_option(selector, value=match["value"])
            print(f"  [OK] {label}: {value}")
        else:
            print(f"  [WARN] {label}: '{value}' not found in dropdown — fill manually")
    except PlaywrightTimeout:
        print(f"  [WARN] {label}: selector '{selector}' not found — skipping")
    except Exception as e:
        print(f"  [WARN] {label}: {e}")


async def safe_check(page, name: str, label: str):
    """Check a checkbox by name, warn if not found."""
    try:
        cb = page.locator(f"input[type='checkbox'][name='{name}']")
        if await cb.count() > 0:
            if not await cb.is_checked():
                await cb.check()
            print(f"  [OK] {label} ({name})")
        else:
            print(f"  [WARN] Checkbox {name} not found — skipping")
    except Exception as e:
        print(f"  [WARN] Checkbox {name}: {e}")


async def safe_fill(page, selector: str, value: str, label: str):
    """Fill a text input or textarea, warn if not found."""
    try:
        await page.wait_for_selector(selector, timeout=5000)
        await page.fill(selector, str(value))
        print(f"  [OK] {label}: {str(value)[:60]}")
    except PlaywrightTimeout:
        print(f"  [WARN] {label}: selector '{selector}' not found — skipping")
    except Exception as e:
        print(f"  [WARN] {label}: {e}")


# ── Form filling ──────────────────────────────────────────────────────────────

async def navigate_to_add_listing(page):
    """Go to Mobile.bg add listing page and check login."""
    print("\n[Browser] Opening Mobile.bg...")
    await page.goto(MOBILE_BG_URL, wait_until="domcontentloaded")
    await page.wait_for_timeout(1500)

    login_link = page.locator("a:has-text('Вход'), a:has-text('Влез'), a[href*='login']")
    if await login_link.count() > 0:
        print("\n[ACTION REQUIRED] You are not logged in to Mobile.bg.")
        print("  Please log in manually in the browser window, then press Enter here to continue...")
        input()
        await page.goto(MOBILE_BG_URL, wait_until="domcontentloaded")
        await page.wait_for_timeout(1500)

    print("[Browser] Add listing page loaded.")


async def fill_step1_form(page, m: dict):
    """Fill all Step 1 form fields using the correct fN field names."""
    print("\n[Step 1] Filling car details form...")

    # Brand (Марка) — f5, cascade triggers model reload
    await safe_select(page, "select[name='f5']", m["brand"], "Марка")
    try:
        await page.wait_for_function(
            "document.querySelector(\"select[name='f6']\")?.options?.length > 1",
            timeout=10000,
        )
    except Exception:
        await page.wait_for_timeout(1500)  # fallback if JS check fails

    # Model (Модел) — f6
    await safe_select(page, "select[name='f6']", m["model"], "Модел")
    await page.wait_for_timeout(500)

    # Fuel/Engine (Двигател) — f8
    await safe_select(page, "select[name='f8']", m["fuel"], "Гориво")
    await page.wait_for_timeout(300)

    # Transmission (Скоростна кутия) — f10
    await safe_select(page, "select[name='f10']", m["transmission"], "Скоростна кутия")
    await page.wait_for_timeout(300)

    # Body type (Категория) — f11
    await safe_select(page, "select[name='f11']", m["body_type"], "Категория")
    await page.wait_for_timeout(300)

    # Price (Цена) — f12
    await safe_fill(page, "input[name='f12']", str(m["price_eur"]), "Цена")

    # Sale type (Вид продажба) — f31, sits right next to the price field
    # Selected by value directly (SALE_TYPE is "1"/"2"/"3", not text)
    try:
        await page.wait_for_selector("select[name='f31']", timeout=5000)
        await page.select_option("select[name='f31']", value=SALE_TYPE)
        print(f"  [OK] Вид продажба: {SALE_TYPE}")
    except Exception as e:
        print(f"  [WARN] Вид продажба: {e}")
    await page.wait_for_timeout(300)

    # Mileage (Пробег) — f16
    await safe_fill(page, "input[name='f16']", m["mileage_km"], "Пробег (km)")

    # Manufacture month (Месец) — f14
    await safe_select(page, "select[name='f14']", m["month"], "Месец на производство")
    await page.wait_for_timeout(300)

    # Manufacture year (Година) — f15
    await safe_select(page, "select[name='f15']", m["year"], "Година на производство")
    await page.wait_for_timeout(300)

    # Color (Цвят) — f17
    await safe_select(page, "select[name='f17']", m["color"], "Цвят")
    await page.wait_for_timeout(300)

    # Displacement (Кубатура) — f30
    if m.get("displacement_cc"):
        await safe_fill(page, "input[name='f30']", m["displacement_cc"], "Кубатура (cc)")

    # Horsepower (Мощност) — f9
    if m.get("horsepower_hp"):
        await safe_fill(page, "input[name='f9']", m["horsepower_hp"], "Мощност (к.с.)")

    # VIN номер — f32
    if m.get("vin") and m["vin"] != "N/A":
        await safe_fill(page, "input[name='f32']", m["vin"], "VIN номер")

    # Description (Допълнителна информация) — f21
    await safe_fill(page, "textarea[name='f21']", m["description"], "Описание")

    # Phone (Мобилен телефон) — f22
    if PHONE_NUMBER:
        await safe_fill(page, "input[name='f22']", PHONE_NUMBER, "Телефон")
    else:
        print("  [INFO] PHONE_NUMBER not set in config — fill phone manually")

    # Region (Находи се в) — f18
    # Selecting this triggers onchange → document.pub.submit() → full page reload.
    # All field values filled above are preserved by the server in the reloaded page.
    try:
        async with page.expect_navigation(timeout=15000):
            await safe_select(page, "select[name='f18']", m["region"], "Регион")
        await page.wait_for_timeout(1500)
        print("  [OK] Page reloaded after region selection")
    except PlaywrightTimeout:
        print("  [WARN] No navigation after region select — city options may not load")

    # City (Населено място) — f19, populated after region reload
    if CITY:
        await safe_select(page, "select[name='f19']", CITY, "Населено място")
    else:
        print("  [INFO] CITY not set in config — select city manually")

    # Feature checkboxes (f35–f129) from Claude mapping
    checkbox_fields = m.get("checkboxes", [])
    if checkbox_fields:
        print(f"\n[Step 1] Checking {len(checkbox_fields)} feature checkboxes...")
        for field_name in checkbox_fields:
            await safe_check(page, field_name, field_name)


async def handle_phone_verification(page) -> bool:
    """Detect phone verification page and wait for user to complete it."""
    await page.wait_for_timeout(1500)

    code_div = page.locator("div.codePage")
    sms_input = page.locator("input#smskey_")

    if await code_div.count() > 0 or await sms_input.count() > 0:
        print("\n" + "=" * 60)
        print("[PHONE VERIFICATION REQUIRED]")
        print("Mobile.bg needs to verify your phone number.")
        print("  1. You should receive an SMS with a 4-digit code.")
        print("  2. Enter the code in the browser field labelled 'Ключ:'")
        print("  3. Click 'ПОТВЪРДИ КЛЮЧА' in the browser.")
        print("=" * 60)
        input("Press Enter here after you have confirmed the code in the browser...")
        await page.wait_for_timeout(2000)
        return True

    return False


async def upload_images(page, image_paths: list[str]):
    """Upload images via the plupload file input on Step 2."""
    if not image_paths:
        print("\n[Step 2] No images to upload.")
        return

    print(f"\n[Step 2] Uploading {len(image_paths)} images...")
    try:
        # plupload HTML5 file input lives inside div#imgUpload
        file_input = page.locator("div#imgUpload input[type='file'][multiple]")
        await file_input.wait_for(timeout=10000)
        await file_input.set_input_files(image_paths, no_wait_after=True)
        print(f"  [OK] Queued {len(image_paths)} images for upload")
        await page.wait_for_timeout(3000)  # give plupload time to process
    except PlaywrightTimeout:
        print("  [WARN] Image file input not found — upload images manually in the browser")
    except Exception as e:
        print(f"  [WARN] Image upload failed: {e} — upload manually")


# ── Main ──────────────────────────────────────────────────────────────────────

async def main(folder: Path, price_override: int | None):
    # 1. Parse car data
    car_data = parse_details(folder)
    if not car_data:
        sys.exit("[ERROR] Could not parse any fields from details.txt")
    print(f"[Data] Loaded car: {car_data.get('Manufacturer', '?')} {car_data.get('Model Group', '?')} {car_data.get('Form Year', '?')}")

    # 2. Get Claude mapping
    options = parse_options(folder)
    print(f"[Data] Found {len(options)} confirmed features in options.txt")
    mapping = get_claude_mapping(car_data, price_override, options)
    mapping["vin"] = car_data.get("VIN", "")

    # 3. Collect images
    images = collect_images(folder)
    print(f"[Data] Found {len(images)} images")

    # 4. Launch browser with persistent profile
    BROWSER_PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as pw:
        context = await pw.chromium.launch_persistent_context(
            str(BROWSER_PROFILE_DIR),
            headless=HEADLESS,
            viewport={"width": 1280, "height": 900},
            args=["--disable-blink-features=AutomationControlled"],
        )
        page = context.pages[0] if context.pages else await context.new_page()

        # 5. Navigate to add listing page
        await navigate_to_add_listing(page)

        # 6. Fill Step 1 form
        await fill_step1_form(page, mapping)

        # 6b. Pause for user review before submitting Step 1
        print("\n" + "=" * 60)
        print("STEP 1 REVIEW: Check the filled form in the browser.")
        print("Fix any fields that were not filled correctly (marked [WARN]).")
        print("=" * 60)
        print("Press Enter to SUBMIT Step 1, or Ctrl+C to cancel.")
        try:
            input()
        except KeyboardInterrupt:
            print("\n[Cancelled] Listing not submitted.")
            await context.close()
            return

        # 7. Submit Step 1
        print("\n[Step 1] Submitting form...")
        try:
            submit_btn = page.locator("a#pubButton")
            await submit_btn.wait_for(timeout=5000)
            await submit_btn.click()
            await page.wait_for_timeout(3000)
            print("  [OK] Clicked 'ПРОДЪЛЖИ'")
        except PlaywrightTimeout:
            print("  [WARN] Submit button #pubButton not found — click 'ПРОДЪЛЖИ' manually")
            input("  Press Enter after submitting Step 1...")

        # 8. Handle phone verification if it appears
        await handle_phone_verification(page)

        # 9. Upload images (Step 2)
        await upload_images(page, images)

        # 10. Advance to Step 3 (publishing type)
        print("\n[Step 2] Advancing to publishing step...")
        try:
            continue_btn = page.locator("a.pubButton")
            await continue_btn.wait_for(timeout=10000)
            await continue_btn.click()
            await page.wait_for_timeout(2000)
            print("  [OK] Clicked 'ПРОДЪЛЖИ'")
        except PlaywrightTimeout:
            print("  [WARN] Continue button not found — click 'ПРОДЪЛЖИ' manually")
            input("  Press Enter when you are on the publishing step...")

        # 11. Pause for user to review and choose publishing type
        print("\n" + "=" * 60)
        print("STEP 3: Select publishing type in the browser.")
        print("Choose between: Нормална обява (free), VIP, TOP, BEST, or SMS.")
        print("Review the listing details and fix anything that was not filled correctly.")
        print("=" * 60)
        print("Press Enter to PUBLISH the listing, or Ctrl+C to cancel.")
        try:
            input()
        except KeyboardInterrupt:
            print("\n[Cancelled] Listing not submitted.")
            await context.close()
            return

        # 12. Click publish
        try:
            publish_btn = page.locator("a#pubbtn")
            await publish_btn.wait_for(timeout=5000)
            await publish_btn.click()
            await page.wait_for_timeout(3000)
            print("[Done] Listing published! Check Mobile.bg for confirmation.")
        except PlaywrightTimeout:
            print("[WARN] Publish button #pubbtn not found — click 'ПУБЛИКУВАЙ' manually.")
            input("Press Enter after publishing...")

        await context.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Auto-post a car listing to Mobile.bg")
    parser.add_argument("folder", help="Path to the car folder (e.g. car_images/41550286)")
    parser.add_argument("--price", type=int, default=None, help="Listing price in EUR (overrides Claude's estimate)")
    args = parser.parse_args()

    folder_path = Path(args.folder)
    if not folder_path.exists():
        sys.exit(f"[ERROR] Folder not found: {folder_path}")

    asyncio.run(main(folder_path, args.price))
