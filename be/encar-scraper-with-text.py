import requests
import os
import time
import json
import sys
from bs4 import BeautifulSoup
from datetime import datetime
from deep_translator import GoogleTranslator

# ─── CONFIG ───────────────────────────────────────────
DELAY = 0.3
FULL_RES = True
DOWNLOAD_BY_TYPE = True
SAVE_TEXT = True
TRANSLATE = True
# ──────────────────────────────────────────────────────

BASE_IMAGE_URL = "https://ci.encar.com"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Referer": "https://fem.encar.com/",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
}

translator = GoogleTranslator(source="ko", target="en")


def parse_args():
    """Parse URL and output folder from command line or prompt user."""
    if len(sys.argv) == 3:
        url = sys.argv[1]
        output_folder = sys.argv[2]
    elif len(sys.argv) == 2:
        url = sys.argv[1]
        output_folder = input("  Output folder path: ").strip() or "car_images"
    else:
        print("\n  Usage: python scraper.py <url_or_id> <output_folder>")
        print("  Example: python scraper.py https://fem.encar.com/cars/detail/41731248 /Users/you/Desktop/cars")
        print("  Example: python scraper.py 41731248 /Users/you/Desktop/cars")
        print("\n  Or just enter them now:")
        url = input("  URL or Car ID: ").strip()
        output_folder = input("  Output folder path: ").strip() or "car_images"

    return url, output_folder


def extract_car_id(url_or_id):
    """Extract car ID from a full URL or return as-is if already an ID."""
    url_or_id = url_or_id.strip().rstrip("/")
    if url_or_id.isdigit():
        return url_or_id
    # Extract last segment from URL
    # handles: https://fem.encar.com/cars/detail/41731248
    parts = url_or_id.split("/")
    for part in reversed(parts):
        if part.isdigit():
            return part
    raise ValueError(f"Could not extract car ID from: {url_or_id}")


def translate(text):
    if not TRANSLATE:
        return text
    if not text or not isinstance(text, str):
        return text
    if not any("\uac00" <= c <= "\ud7a3" for c in text):
        return text
    try:
        return translator.translate(text)
    except Exception:
        return text


def get_page_data(car_id):
    url = f"https://fem.encar.com/cars/detail/{car_id}"
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        print(f"  Page status: {r.status_code}")
        if r.status_code != 200:
            print(f"  [ERROR] Could not load page for car {car_id}")
            return None
        soup = BeautifulSoup(r.text, "html.parser")
        for script in soup.find_all("script"):
            if script.string and "__PRELOADED_STATE__" in script.string:
                raw = script.string.replace("__PRELOADED_STATE__ = ", "").strip()
                return json.loads(raw)
        print("  [ERROR] Could not find __PRELOADED_STATE__")
        return None
    except Exception as e:
        print(f"  [ERROR] Failed to fetch car {car_id}: {e}")
        return None


def extract_car_details(data, car_id):
    base = data.get("cars", {}).get("base", {})
    category = base.get("category", {})
    spec = base.get("spec", {})
    advertisement = base.get("advertisement", {})
    contact = base.get("contact", {})
    manage = base.get("manage", {})

    year_month = category.get("yearMonth", "")
    if year_month:
        formatted_date = f"{year_month[:4]}/{year_month[4:]}"
    else:
        formatted_date = "N/A"

    return {
        "Car ID":               car_id,
        "VIN":                  base.get("vin", "N/A"),
        "Plate Number":         base.get("vehicleNo", "N/A"),
        "Page URL":             f"https://fem.encar.com/cars/detail/{car_id}",
        "Manufacturer":         category.get("manufacturerEnglishName") or translate(category.get("manufacturerName", "N/A")),
        "Model Group":          category.get("modelGroupEnglishName") or translate(category.get("modelGroupName", "N/A")),
        "Model":                translate(category.get("modelName", "N/A")),
        "Grade":                category.get("gradeEnglishName") or translate(category.get("gradeName", "N/A")),
        "Grade Detail":         category.get("gradeDetailEnglishName") or translate(category.get("gradeDetailName", "N/A")),
        "Form Year":            category.get("formYear", "N/A"),
        "Registration Date":    formatted_date,
        "Mileage (km)":         f"{spec.get('mileage', 'N/A'):,}" if isinstance(spec.get("mileage"), int) else "N/A",
        "Displacement (cc)":    f"{spec.get('displacement', 'N/A'):,}" if isinstance(spec.get("displacement"), int) else "N/A",
        "Transmission":         translate(spec.get("transmissionName", "N/A")),
        "Fuel":                 translate(spec.get("fuelName", "N/A")),
        "Color":                translate(spec.get("colorName", "N/A")),
        "Body Type":            translate(spec.get("bodyName", "N/A")),
        "Seats":                spec.get("seatCount", "N/A"),
        "Price (KRW 만원)":     advertisement.get("price", "N/A"),
        "Status":               advertisement.get("status", "N/A"),
        "Seller Type":          contact.get("userType", "N/A"),
        "Seller Location":      translate(contact.get("address", "N/A")),
        "View Count":           manage.get("viewCount", "N/A"),
        "Wishlist Count":       manage.get("subscribeCount", "N/A"),
        "Listed Date":          manage.get("firstAdvertisedDateTime", "N/A"),
    }


def save_car_details(car_id, details, folder):
    os.makedirs(folder, exist_ok=True)
    filepath = os.path.join(folder, "details.txt")
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(f"{'='*50}\n")
        f.write(f"  CAR DETAILS — {car_id}\n")
        f.write(f"{'='*50}\n\n")
        for key, value in details.items():
            f.write(f"  {key:<25} {value}\n")
        f.write(f"\n{'='*50}\n")
    print(f"  [OK] Details saved to details.txt")
    print(f"\n  {'='*40}")
    for key, value in details.items():
        print(f"  {key:<25} {value}")
    print(f"  {'='*40}\n")


def get_car_options(car_id):
    url = f"https://fem.encar.com/cars/option/{car_id}"
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(url, wait_until="networkidle", timeout=60000)
            page.wait_for_selector("strong.U4KPcGOvJA", timeout=15000)
            html = page.content()
            browser.close()

        soup = BeautifulSoup(html, "html.parser")
        options = {}
        current_category = "General"

        for tag in soup.select("strong.U4KPcGOvJA, li"):
            if tag.name == "strong":
                current_category = translate(tag.get_text(strip=True))
                options[current_category] = {"present": [], "absent": []}
            elif tag.name == "li":
                spans = tag.find_all("span")
                if len(spans) < 2:
                    continue
                name = translate(spans[1].get_text(strip=True))
                details = translate(spans[2].get_text(strip=True)) if len(spans) > 2 else ""
                full_name = f"{name} {details}".strip()
                if "TIagOErkNG" in tag.get("class", []):
                    options[current_category]["present"].append(full_name)
                else:
                    options[current_category]["absent"].append(full_name)

        return options
    except Exception as e:
        print(f"  [ERROR] Failed to fetch options: {e}")
        return {}


def save_options(car_id, options, folder):
    os.makedirs(folder, exist_ok=True)
    filepath = os.path.join(folder, "options.txt")
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(f"{'='*50}\n")
        f.write(f"  OPTIONS — {car_id}\n")
        f.write(f"{'='*50}\n\n")
        for category, items in options.items():
            if not category.strip():
                continue
            f.write(f"\n  [{category}]\n")
            for opt in items["present"]:
                f.write(f"    ✓  {opt}\n")
            for opt in items["absent"]:
                f.write(f"    ✗  {opt}\n")
        f.write(f"\n{'='*50}\n")
    print(f"  [OK] Options saved to options.txt")
    for category, items in options.items():
        if not category.strip():
            continue
        print(f"\n  [{category}]")
        for opt in items["present"]:
            print(f"    ✓  {opt}")
        for opt in items["absent"]:
            print(f"    ✗  {opt}")


def build_image_url(path):
    clean_path = path.split("?")[0]
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    return (
        f"{BASE_IMAGE_URL}/carpicture{clean_path}"
        f"?impolicy=heightRate&rh=384&cw=640&ch=384&cg=Center"
        f"&wtmk=https://ci.encar.com/wt_mark/w_mark_04.png"
        f"&t={timestamp}"
    )


def download_photo(car_id, photo, output_folder):
    path = photo.get("path", "")
    code = photo.get("code", "000")
    photo_type = photo.get("type", "UNKNOWN")

    if not path:
        return

    folder = os.path.join(output_folder, car_id, photo_type) if DOWNLOAD_BY_TYPE else os.path.join(output_folder, car_id)
    os.makedirs(folder, exist_ok=True)

    filename = f"{code}.jpg"
    filepath = os.path.join(folder, filename)

    if os.path.exists(filepath):
        print(f"  [SKIP] Already exists: {filename}")
        return

    img_url = build_image_url(path)
    try:
        r = requests.get(img_url, headers=HEADERS, stream=True, timeout=15)
        if r.status_code != 200:
            print(f"  [FAIL] {r.status_code} → {img_url}")
            return
        with open(filepath, "wb") as f:
            for chunk in r.iter_content(1024):
                f.write(chunk)
        print(f"  [OK] {photo_type}/{filename}")
        time.sleep(DELAY)
    except Exception as e:
        print(f"  [ERROR] {filename}: {e}")


def scrape_car(car_id, output_folder):
    print(f"\n{'─'*50}")
    print(f" Car ID: {car_id}")
    print(f" Output: {output_folder}")
    print(f"{'─'*50}")

    data = get_page_data(car_id)
    if not data:
        print(f"  No data found. Skipping.")
        return

    photos = data.get("cars", {}).get("base", {}).get("photos", [])
    print(f"  Found {len(photos)} photos")

    if SAVE_TEXT:
        folder = os.path.join(output_folder, car_id)
        print("  Translating details...")
        details = extract_car_details(data, car_id)
        save_car_details(car_id, details, folder)
        print("  Fetching options...")
        options = get_car_options(car_id)
        save_options(car_id, options, folder)

    for photo in photos:
        download_photo(car_id, photo, output_folder)

    print(f"\n  Done: {len(photos)} photos for car {car_id}")


def main():
    url, output_folder = parse_args()

    try:
        car_id = extract_car_id(url)
    except ValueError as e:
        print(f"\n  [ERROR] {e}")
        sys.exit(1)

    print(f"\n Encar Image Scraper")
    print(f" Car ID:       {car_id}")
    print(f" Output:       {output_folder}")
    print(f" Translation:  {'ON' if TRANSLATE else 'OFF'}\n")

    scrape_car(car_id, output_folder)

    print(f"\n All done. Check your '{output_folder}' folder.")


if __name__ == "__main__":
    main()