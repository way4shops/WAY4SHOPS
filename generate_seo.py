import csv
import html
import io
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone

SITE_URL = "https://www.way4shops.com"
OUTPUT_DIR = "shops"
SITEMAP_FILE = "sitemap.xml"
LOCAL_SOURCES_FILE = "csv_sources.txt"


def configure_csv_field_limit():
    limit = sys.maxsize
    while limit >= 131072:
        try:
            csv.field_size_limit(limit)
            return
        except OverflowError:
            limit //= 10


def normalize_sheet_url(url):
    u = str(url or "").strip()
    if "/pubhtml" in u:
        u = u.replace("/pubhtml", "/pub")
        if "output=csv" not in u:
            sep = "&" if "?" in u else "?"
            u = f"{u}{sep}output=csv"
    return u


def extract_urls_from_text(text):
    if not text:
        return []
    cleaned_lines = []
    for line in str(text).splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            cleaned_lines.append(line)
    joined = "\n".join(cleaned_lines)
    parts = re.split(r"[\n,]+", joined)
    urls = []
    for p in parts:
        u = p.strip().strip('"').strip("'")
        if u.startswith("http://") or u.startswith("https://"):
            urls.append(normalize_sheet_url(u))
    return urls


def fetch_text(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8-sig", errors="replace")


def get_master_list_urls():
    master_url = os.environ.get("MASTER_CSV_LIST_URL", "").strip()
    if not master_url:
        return []
    try:
        raw_master = fetch_text(normalize_sheet_url(master_url))
        stripped = raw_master.lstrip()
        if stripped.startswith("[") or stripped.startswith("{"):
            data = json.loads(raw_master)
            found = []

            def walk(obj):
                if isinstance(obj, str) and (obj.startswith("http://") or obj.startswith("https://")):
                    found.append(normalize_sheet_url(obj.strip()))
                elif isinstance(obj, list):
                    for item in obj:
                        walk(item)
                elif isinstance(obj, dict):
                    for v in obj.values():
                        walk(v)

            walk(data)
            return found

        urls = extract_urls_from_text(raw_master)
        reader = csv.reader(io.StringIO(raw_master))
        for row in reader:
            for cell in row:
                cell = (cell or "").strip()
                if cell.startswith("http://") or cell.startswith("https://"):
                    urls.append(normalize_sheet_url(cell))
        return urls
    except Exception as e:
        print(f"WARNING: Failed to read MASTER_CSV_LIST_URL: {e}")
        return []


def get_csv_urls():
    urls = []

    raw_secret = os.environ.get("SHEET_CSV_URL", "").strip()
    urls.extend(extract_urls_from_text(raw_secret))

    urls.extend(get_master_list_urls())

    if os.path.exists(LOCAL_SOURCES_FILE):
        try:
            with open(LOCAL_SOURCES_FILE, "r", encoding="utf-8-sig") as f:
                urls.extend(extract_urls_from_text(f.read()))
        except Exception as e:
            print(f"WARNING: Failed to read {LOCAL_SOURCES_FILE}: {e}")

    unique_urls = list(dict.fromkeys(urls))
    if not unique_urls:
        raise ValueError("No CSV URLs found in SHEET_CSV_URL, MASTER_CSV_LIST_URL, or csv_sources.txt.")
    return unique_urls


def slugify(text):
    text = str(text or "").strip().lower()
    text = re.sub(r"[^a-z0-9\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text).strip("-")
    return text or "shop"


def pick(row, key):
    lower_map = {str(k).strip().lower(): str(v or "").strip() for k, v in row.items() if k}
    return lower_map.get(key.lower(), "")


def fetch_rows(csv_url):
    configure_csv_field_limit()
    csv_url = normalize_sheet_url(csv_url)
    data = fetch_text(csv_url, timeout=30)
    head = data.lstrip()[:200].lower()
    if head.startswith("<!doctype") or head.startswith("<html"):
        raise ValueError("SKIPPED (HTML response instead of CSV)")
    reader = csv.DictReader(io.StringIO(data))
    return list(reader)


def safe_url(raw):
    u = str(raw or "").strip()
    if not u:
        return ""
    if u.lower().startswith("data:"):
        return ""
    for prefix in ("https://data:", "http://data:"):
        if u.lower().startswith(prefix):
            return ""
    if not (u.startswith("http://") or u.startswith("https://")):
        u = "https://" + u
    return u


def safe_image_src(raw):
    u = str(raw or "").strip()
    if not u:
        return ""
    # Fix accidental https://data:... or http://data:... prefixes on base64 data URIs
    for prefix in ("https://data:", "http://data:"):
        if u.lower().startswith(prefix):
            u = "data:" + u[len(prefix):]
            break
    if u.lower().startswith("data:image/"):
        cleaned = "".join(u.split())
        if ";base64," in cleaned.lower():
            return cleaned
        return ""
    if u.lower().startswith("data:"):
        return ""
    if not (u.startswith("http://") or u.startswith("https://")):
        u = "https://" + u
    return u


def build_html(
    Timestamp,
    Status,
    Name,
    Owner,
    Category,
    Desc,
    Address,
    Phone,
    Whatsapp,
    Website,
    Youtube,
    Amount,
    PaymentMode,
    Image,
    page_url,
):
    title = html.escape(f"{Name} - {Category or 'Way4Shops'} | Way4Shops")
    meta_desc = html.escape(
        Desc or f"{Name} ({Category}) in {Address}. Contact via Call or WhatsApp on Way4Shops."
    )
    wa_digits = re.sub(r"[^0-9]", "", Whatsapp) if Whatsapp else ""
    web_url = safe_url(Website)
    yt_url = safe_url(Youtube)
    img_src = safe_image_src(Image)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title}</title>
  <meta name="description" content="{meta_desc}" />
  <link rel="canonical" href="{html.escape(page_url)}" />
  <style>
    body {{ font-family: Arial, sans-serif; max-width: 720px; margin: 24px auto; padding: 0 16px; line-height: 1.6; color: #222; }}
    .card {{ border: 1px solid #e2e8f0; border-radius: 12px; padding: 20px; }}
    .hero-img {{ width: 100%; max-height: 320px; object-fit: cover; border-radius: 10px; margin-bottom: 14px; }}
    .btn {{ display: inline-block; margin: 8px 8px 0 0; padding: 10px 16px; border-radius: 8px; text-decoration: none; color: #fff; background: #0f766e; }}
    .wa {{ background: #15803d; }}
    .muted {{ color: #64748b; font-size: 14px; }}
  </style>
</head>
<body>
  <div class="card">
    {f'<img class="hero-img" src="{html.escape(img_src)}" alt="{html.escape(Name)}" />' if img_src else ""}
    <h1>{html.escape(Name)}</h1>
    {f'<p class="muted">{html.escape(Category)}</p>' if Category else ""}
    {f"<p><strong>Owner:</strong> {html.escape(Owner)}</p>" if Owner else ""}
    {f"<p><strong>Address:</strong> {html.escape(Address)}</p>" if Address else ""}
    {f"<p>{html.escape(Desc)}</p>" if Desc else ""}
    <div>
      {f'<a class="btn" href="tel:{html.escape(Phone)}">Call: {html.escape(Phone)}</a>' if Phone else ""}
      {f'<a class="btn wa" href="https://wa.me/{wa_digits}" target="_blank" rel="noopener">WhatsApp</a>' if wa_digits else ""}
      {f'<a class="btn" href="{html.escape(web_url)}" target="_blank" rel="noopener">Website</a>' if web_url else ""}
      {f'<a class="btn" href="{html.escape(yt_url)}" target="_blank" rel="noopener">YouTube</a>' if yt_url else ""}
    </div>
    <p class="muted" style="margin-top:20px;">Listed on <a href="{SITE_URL}">Way4Shops</a> — Connecting Shops, Connecting People.</p>
  </div>
</body>
</html>
"""


def main():
    configure_csv_field_limit()
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    urls = get_csv_urls()
    print(f"Found {len(urls)} unique Google Sheet CSV URL(s).")

    sitemap_urls = [SITE_URL + "/"]
    seen_slugs = set()
    total_pages = 0

    for idx, url in enumerate(urls, start=1):
        try:
            rows = fetch_rows(url)
            print(f"[{idx}/{len(urls)}] Loaded {len(rows)} rows")
        except Exception as e:
            print(f"[{idx}/{len(urls)}] ERROR reading sheet: {e}")
            continue

        for row_num, row in enumerate(rows, start=2):
            if idx == 1 and row_num == 2:
                print("DEBUG HEADERS:", list(row.keys()))

            Timestamp = pick(row, "Timestamp")
            Status = pick(row, "Status")
            if Status.lower() not in ("approved", "auto approved", "active", "pending"):
                continue

            Name = pick(row, "Name")
            if not Name:
                continue

            Owner = pick(row, "Owner")
            Category = pick(row, "Category")
            Desc = pick(row, "Desc")
            Address = pick(row, "Address")
            Phone = pick(row, "Phone")
            Whatsapp = pick(row, "Whatsapp") or Phone
            Website = pick(row, "Website")
            Youtube = pick(row, "Youtube")
            Amount = pick(row, "Amount")
            PaymentMode = pick(row, "PaymentMode")
            Image = pick(row, "Image")

            base_slug = slugify(f"{Name}-{Address or Category}")
            slug = base_slug
            counter = 2
            while slug in seen_slugs:
                slug = f"{base_slug}-{counter}"
                counter += 1
            seen_slugs.add(slug)

            filename = f"{slug}.html"
            filepath = os.path.join(OUTPUT_DIR, filename)
            page_url = f"{SITE_URL}/{OUTPUT_DIR}/{filename}"

            page_html = build_html(
                Timestamp,
                Status,
                Name,
                Owner,
                Category,
                Desc,
                Address,
                Phone,
                Whatsapp,
                Website,
                Youtube,
                Amount,
                PaymentMode,
                Image,
                page_url,
            )
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(page_html)

            sitemap_urls.append(page_url)
            total_pages += 1

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    xml_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for u in sitemap_urls:
        xml_lines.append("  <url>")
        xml_lines.append(f"    <loc>{html.escape(u)}</loc>")
        xml_lines.append(f"    <lastmod>{today}</lastmod>")
        xml_lines.append("  </url>")
    xml_lines.append("</urlset>")

    with open(SITEMAP_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(xml_lines) + "\n")

    print(f"Done! Generated {total_pages} shop SEO pages and updated {SITEMAP_FILE}.")


if __name__ == "__main__":
    main()
