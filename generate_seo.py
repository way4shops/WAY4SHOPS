import csv
import html
import io
import os
import re
import urllib.request
from datetime import datetime, timezone

SITE_URL = "https://way4shops.com"
OUTPUT_DIR = "shops"
SITEMAP_FILE = "sitemap.xml"


def get_csv_urls():
    raw = os.environ.get("SHEET_CSV_URL", "").strip()
    if not raw:
        raise ValueError("SHEET_CSV_URL secret is empty.")
    # కామా (,) లేదా కొత్త లైన్ (\n) తో వేరు చేసిన అన్ని లింకులను తీసుకుంటుంది
    parts = re.split(r"[\n,]+", raw)
    return [p.strip() for p in parts if p.strip().startswith("http")]


def slugify(text):
    text = str(text or "").strip().lower()
    text = re.sub(r"[^a-z0-9\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text).strip("-")
    return text or "shop"


def pick(row, *keys):
    lower_map = {str(k).strip().lower(): str(v or "").strip() for k, v in row.items() if k}
    for k in keys:
        val = lower_map.get(k.lower(), "")
        if val:
            return val
    return ""


def fetch_rows(csv_url):
    req = urllib.request.Request(csv_url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read().decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(data))
    return list(reader)


def build_html(shop_name, category, village, city, state, phone, whatsapp, address, desc, page_url):
    title = html.escape(f"{shop_name} - {village or city or state} | Way4Shops")
    meta_desc = html.escape(
        desc or f"{shop_name} ({category}) in {village or city}, {state}. Contact via Call or WhatsApp on Way4Shops."
    )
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
    .btn {{ display: inline-block; margin: 8px 8px 0 0; padding: 10px 16px; border-radius: 8px; text-decoration: none; color: #fff; background: #0f766e; }}
    .wa {{ background: #15803d; }}
    .muted {{ color: #64748b; font-size: 14px; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>{html.escape(shop_name)}</h1>
    <p class="muted">{html.escape(" • ".join([x for x in [category, village, city, state] if x]))}</p>
    {f"<p><strong>Address:</strong> {html.escape(address)}</p>" if address else ""}
    {f"<p>{html.escape(desc)}</p>" if desc else ""}
    <div>
      {f'<a class="btn" href="tel:{html.escape(phone)}">Call: {html.escape(phone)}</a>' if phone else ""}
      {f'<a class="btn wa" href="https://wa.me/{re.sub(r"[^0-9]", "", whatsapp)}" target="_blank" rel="noopener">WhatsApp</a>' if whatsapp else ""}
    </div>
    <p class="muted" style="margin-top:20px;">Listed on <a href="{SITE_URL}">Way4Shops</a> — Connecting Shops, Connecting People.</p>
  </div>
</body>
</html>
"""


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    urls = get_csv_urls()
    print(f"Found {len(urls)} Google Sheet CSV URL(s).")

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
        :print("DEBUG HEADERS:",list(rows.keys()))
       if row_num== 2:
        print("DEBUG ROW:" row)
            status = (pick(row, "status", "approval", "approved", "state_status", "verify", "verified") or"").lower() .strip()
            if status not in ( "approved", "auto approved", "pending" ):
                continue

            shop_name = pick(row, "shop name", "shop_name", "name", "business name", "shop")
            if not shop_name:
                continue

            category = pick(row, "category", "type")
            village = pick(row, "village", "town", "area", "mandal")
            city = pick(row, "city", "district")
            state = pick(row, "state")
            phone = pick(row, "phone", "mobile", "contact", "call")
            whatsapp = pick(row, "whatsapp", "wa") or phone
            address = pick(row, "address", "location")
            desc = pick(row, "description", "details", "about", "services")

            base_slug = slugify(f"{shop_name}-{village or city or state}")
            slug = base_slug
            counter = 2
            while slug in seen_slugs:
                slug = f"{base_slug}-{counter}"
                counter += 1
            seen_slugs.add(slug)

            filename = f"{slug}.html"
            filepath = os.path.join(OUTPUT_DIR, filename)
            page_url = f"{SITE_URL}/{OUTPUT_DIR}/{filename}"

            page_html = build_html(shop_name, category, village, city, state, phone, whatsapp, address, desc, page_url)
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(page_html)

            sitemap_urls.append(page_url)
            total_pages += 1

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    xml_lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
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
