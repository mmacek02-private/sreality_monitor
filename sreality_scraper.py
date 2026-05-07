# -*- coding: utf-8 -*-
#!/usr/bin/env python3
"""
Sreality Monitor - Verze s rozdělením na Nové a Starší inzeráty + Datum.

Opravená verze: Používá locality_region_id pro zúžení výsledků na kraj
a haversine filtr pro přesný rádius kolem cílové obce.

Funkce:
1. Stáhne inzeráty z API (zúženo na kraj/okres).
2. Lokálně odfiltruje dle GPS vzdálenosti od cílové obce.
3. Rozdělí na Nové (nejsou v DB) a Existující (jsou v DB).
4. Pošle e-mail se dvěma sekcemi.
"""

import requests
import sqlite3
import smtplib
import logging
import os
import json
import time
import math
import re
import sys
import uuid
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.image import MIMEImage
from email.header import Header
from dotenv import load_dotenv
from pathlib import Path

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
LOG_FILE = BASE_DIR / "sreality_monitor.log"
DB_FILE = BASE_DIR / "sreality_listings.db"
SEARCH_CONFIG_FILE = BASE_DIR / "search_config.json"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)

CATEGORY_MAIN = {"byty": 1, "domy": 2, "pozemky": 3, "komercni": 4, "ostatni": 5}
CATEGORY_TYPE = {"prodej": 1, "pronajem": 2, "drazby": 3, "podily": 4}

CATEGORY_SUB_POZEMKY = {
    "bydleni": 19, "komercni": 18, "pole": 20, "lesy": 22,
    "louky": 21, "zahrady": 16, "ostatni": 25, "rybniky": 23, "sady_vinice": 24,
}

SORT_OPTIONS = {"nejnovejsi": 0, "nejlevnejsi": 1, "nejdrazsi": 2, "nejvetsi": 3, "nejmensi": 4}

URL_TRANS_TYPES = {1: "prodej", 2: "pronajem", 3: "drazby"}
URL_PROP_TYPES = {1: "byt", 2: "dum", 3: "pozemek", 4: "komercni", 5: "ostatni"}

# Názvy krajů (pro logy)
REGION_NAMES = {
    10: "Karlovarský", 11: "Ústecký", 12: "Liberecký", 13: "Plzeňský",
    14: "Středočeský", 15: "Královéhradecký", 16: "Pardubický",
    17: "Jihočeský", 18: "Vysočina", 19: "Jihomoravský",
    20: "Olomoucký", 21: "Zlínský", 22: "Moravskoslezský",
    100: "Praha",
}


class SrealityMonitor:
    API_BASE = "https://www.sreality.cz/api/cs/v2/estates"
    WEB_BASE = "https://www.sreality.cz/detail"

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json",
            "Referer": "https://www.sreality.cz/",
        })
        self.config = self._load_search_config()
        self._init_database()

    def _load_search_config(self):
        try:
            with open(SEARCH_CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Chyba konfigurace: {e}")
            return {}

    def _init_database(self):
        try:
            conn = sqlite3.connect(str(DB_FILE))
            c = conn.cursor()

            c.execute("""
                CREATE TABLE IF NOT EXISTS listings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    hash_id INTEGER UNIQUE NOT NULL,
                    title TEXT, locality TEXT, price INTEGER, price_text TEXT,
                    area REAL, url TEXT, image_url TEXT, distance_km REAL,
                    first_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    notified INTEGER DEFAULT 0
                )
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS check_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    check_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    total_found INTEGER, new_found INTEGER, email_sent INTEGER DEFAULT 0
                )
            """)

            # Migrace - přidat sloupec distance_km pokud chybí
            c.execute("PRAGMA table_info(listings)")
            columns = [info[1] for info in c.fetchall()]
            if "distance_km" not in columns:
                try:
                    c.execute("ALTER TABLE listings ADD COLUMN distance_km REAL")
                except:
                    pass

            conn.commit()
            conn.close()
        except Exception as e:
            logger.error(f"Kritická chyba DB: {e}")

    def _build_api_params(self):
        """Sestaví parametry pro Sreality API.

        Strategie filtrování lokality:
        1. Použije locality_region_id (kraj) pro zúžení výsledků na serveru.
           To dramaticky sníží počet výsledků (z ~26000 na stovky).
        2. Přesný rádius se odfiltruje lokálně pomocí GPS haversine.

        Poznámka: Parametry jako gps_min_lat, locality_entity_id apod.
        Sreality API ignoruje — nejsou to platné parametry pro endpoint /v2/estates.
        """
        cfg = self.config
        if not cfg:
            return {}

        params = {
            "category_main_cb": str(CATEGORY_MAIN.get(cfg.get("typ_nemovitosti", "pozemky"), 3)),
            "category_type_cb": str(CATEGORY_TYPE.get(cfg.get("typ_nabidky", "prodej"), 1)),
            "per_page": "60",
            "page": "1",
            "sort": str(SORT_OPTIONS.get(cfg.get("razeni", "nejnovejsi"), 0)),
            "tms": str(int(time.time())),
        }

        # Podkategorie pozemků
        sub_codes = [str(CATEGORY_SUB_POZEMKY.get(c)) for c in cfg.get("kategorie", []) if CATEGORY_SUB_POZEMKY.get(c)]
        if sub_codes:
            params["category_sub_cb"] = ",".join(sub_codes)

        # Lokální GPS filtr - uložíme pro pozdější haversine filtraci
        loc = cfg.get("lokalita", {})
        self._filter_lat = loc.get("lat")
        self._filter_lon = loc.get("lon")
        self._filter_radius_km = loc.get("vzdalenost_km", 0)

        # === KLÍČOVÁ OPRAVA: Filtrování lokality přes API ===
        # Použijeme locality_region_id (kraj) — toto API spolehlivě přijímá.
        # Případně locality_district_id (okres) pro ještě přesnější filtr.
        region_id = loc.get("region_id")
        district_id = loc.get("district_id")

        if district_id:
            # Okres je přesnější filtr — méně výsledků k projití
            params["locality_district_id"] = str(district_id)
            logger.info(f"API filtr: okres ID {district_id}")
        elif region_id:
            # Kraj — stále výrazně zúží výsledky
            region_name = REGION_NAMES.get(region_id, f"ID {region_id}")
            params["locality_region_id"] = str(region_id)
            logger.info(f"API filtr: {region_name} kraj (region_id={region_id})")
        else:
            # Fallback: celá ČR (nedoporučeno — příliš mnoho výsledků)
            params["locality_country_id"] = "112"
            logger.warning("Žádný region/district filtr! Stahuji z celé ČR.")

        # Cenový filtr
        price = cfg.get("cena", {})
        params["czk_price_summary_order2"] = f"{price.get('cena_od_kc', 0)}|{price.get('cena_do_kc', 10000000000)}"

        # Plošný filtr
        area = cfg.get("vlastnosti_nemovitosti", {})
        params["usable_area"] = f"{area.get('plocha_pozemku_od_m2', 0)}|{area.get('plocha_pozemku_do_m2', 10000000000)}"

        return params

    def fetch_listings(self):
        """Stáhne inzeráty z API a odfiltruje dle GPS vzdálenosti."""
        base_params = self._build_api_params()
        if not base_params:
            return []

        loc = self.config.get("lokalita", {})
        loc_name = loc.get("nazev", "?")
        radius = loc.get("vzdalenost_km", 0)
        logger.info(f"Hledám: {loc_name}, rádius {radius} km")
        logger.info(f"API URL: {self.API_BASE}")
        logger.info(f"API Params: {json.dumps(base_params, ensure_ascii=False)}")

        all_estates = []
        current_page = 1
        total_size = None

        while True:
            base_params["page"] = str(current_page)
            try:
                resp = self.session.get(self.API_BASE, params=base_params, timeout=20)
                resp.raise_for_status()
                data = resp.json()
            except Exception as e:
                logger.error(f"Chyba stahování str. {current_page}: {e}")
                break

            estates = data.get("_embedded", {}).get("estates", [])
            if not estates:
                break

            if total_size is None:
                total_size = data.get("result_size", 0)
                logger.info(f"Celkem na serveru: {total_size} inzerátů (po API filtrech)")

                # Bezpečnostní pojistka — pokud API vrací příliš mnoho výsledků,
                # pravděpodobně se region_id/district_id ignoruje
                if total_size > 5000:
                    logger.warning(
                        f"Příliš mnoho výsledků ({total_size})! "
                        f"API pravděpodobně ignoruje locality filtr. "
                        f"Omezuji stahování na 5000."
                    )

            all_estates.extend(estates)

            if len(all_estates) >= total_size:
                break
            if len(all_estates) >= 5000:
                logger.warning("Dosažen limit 5000 stažených inzerátů.")
                break

            current_page += 1
            time.sleep(0.3)

        logger.info(f"Staženo z API: {len(all_estates)} inzerátů (stránek: {current_page})")
        return self._filter_listings_locally(all_estates)

    def _filter_listings_locally(self, estates_raw):
        """Odfiltruje inzeráty podle GPS vzdálenosti od cílového bodu."""
        filtered = []
        skipped_no_gps = 0
        skipped_distance = 0

        center_lat = self._filter_lat
        center_lon = self._filter_lon
        radius = self._filter_radius_km

        if not radius or not center_lat or not center_lon:
            # Bez GPS filtru — vrátíme vše
            for raw in estates_raw:
                item = self._parse_estate(raw)
                if item:
                    filtered.append(item)
            logger.info(f"Bez GPS filtru: {len(filtered)} inzerátů.")
            return filtered

        for raw in estates_raw:
            item = self._parse_estate(raw)
            if not item:
                continue

            if item["lat"] and item["lon"]:
                dist = self._haversine_distance(center_lat, center_lon, item["lat"], item["lon"])
                if dist <= radius:
                    item["distance_km"] = round(dist, 1)
                    filtered.append(item)
                else:
                    skipped_distance += 1
            else:
                skipped_no_gps += 1

        logger.info(
            f"GPS filtr ({radius} km od [{center_lat}, {center_lon}]): "
            f"{len(filtered)} vyhovuje, {skipped_distance} mimo rádius, "
            f"{skipped_no_gps} bez GPS"
        )
        return filtered

    def _parse_estate(self, estate):
        try:
            hid = estate.get("hash_id")
            if not hid:
                return None

            title = estate.get("name", "Bez názvu")

            price = estate.get("price", 0)
            price_data = estate.get("price_czk", {})
            price_txt_raw = price_data.get("name", "")

            if price <= 1 and price_txt_raw:
                price_text = price_txt_raw
            elif price > 1:
                price_text = f"{price:,.0f} Kč".replace(",", " ")
            else:
                price_text = "Cena neuvedena"

            # Plocha z labels nebo názvu
            area = 0
            for label in estate.get("labels", []):
                val = " ".join([str(x) for x in label]) if isinstance(label, list) else str(label)
                if "m²" in val:
                    try:
                        area = float(val.replace("m²", "").replace("\xa0", "").replace(" ", "").strip())
                        break
                    except:
                        pass

            if area == 0:
                match = re.search(r'(\d+(?:[\s\.]\d+)*)\s*m2', title.replace("²", "2"), re.IGNORECASE)
                if match:
                    try:
                        clean_num = match.group(1).replace(" ", "").replace(".", "").replace("\xa0", "")
                        area = float(clean_num)
                    except:
                        pass

            lat = estate.get("gps", {}).get("lat")
            lon = estate.get("gps", {}).get("lon")

            # --- KONSTRUKCE URL ---
            seo_data = estate.get("seo", {})
            cat_type_id = seo_data.get("category_type_cb") or CATEGORY_TYPE.get(self.config.get("typ_nabidky", "prodej"), 1)
            cat_main_id = seo_data.get("category_main_cb") or CATEGORY_MAIN.get(self.config.get("typ_nemovitosti", "pozemky"), 3)

            str_type = URL_TRANS_TYPES.get(cat_type_id, "prodej")
            str_main = URL_PROP_TYPES.get(cat_main_id, "pozemek")
            seo_loc = seo_data.get("locality")

            url_parts = [self.WEB_BASE, str_type, str_main, "bydleni"]
            if seo_loc:
                url_parts.append(seo_loc.strip("-"))
            url_parts.append(str(hid))
            url = "/".join(url_parts)

            return {
                "hash_id": hid,
                "title": title,
                "locality": estate.get("locality", ""),
                "price": price,
                "price_text": price_text,
                "area": area,
                "url": url,
                "image_url": estate.get("_links", {}).get("images", [{}])[0].get("href", ""),
                "lat": lat,
                "lon": lon,
                "distance_km": 0,
            }
        except Exception as e:
            logger.error(f"Chyba parsování: {e}")
            return None

    def _haversine_distance(self, lat1, lon1, lat2, lon2):
        """Výpočet vzdálenosti dvou GPS bodů v km (Haversinova formule)."""
        R = 6371
        dlat = math.radians(lat2 - lat1)
        dlon = math.radians(lon2 - lon1)
        a = (math.sin(dlat / 2) ** 2 +
             math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) *
             math.sin(dlon / 2) ** 2)
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        return R * c

    def process_and_notify(self, listings):
        """Rozdělí inzeráty na nové a staré, uloží do DB a pošle mail."""
        new_items = []
        existing_items = []

        try:
            conn = sqlite3.connect(str(DB_FILE))
            c = conn.cursor()

            for l in listings:
                c.execute("SELECT first_seen FROM listings WHERE hash_id=?", (l["hash_id"],))
                row = c.fetchone()

                if row:
                    l["date_found"] = row[0]
                    existing_items.append(l)
                    c.execute("UPDATE listings SET last_seen=CURRENT_TIMESTAMP WHERE hash_id=?", (l["hash_id"],))
                else:
                    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    l["date_found"] = now_str
                    new_items.append(l)
                    c.execute("""
                        INSERT INTO listings (hash_id, title, locality, price, price_text, area, url, image_url, distance_km, first_seen)
                        VALUES (?,?,?,?,?,?,?,?,?,?)""",
                        (l["hash_id"], l["title"], l["locality"], l["price"],
                         l["price_text"], l["area"], l["url"], l["image_url"],
                         l["distance_km"], now_str))
                    logger.info(f"NOVÝ: {l['title']} — {l['locality']} ({l['distance_km']} km)")

            conn.commit()
            conn.close()
        except Exception as e:
            logger.error(f"DB Error: {e}")
            return

        logger.info(f"Nalezeno {len(new_items)} nových inzerátů (a {len(existing_items)} starých).")
        # Vždy poslat e-mail, i když nejsou nové záznamy.
        self.send_email(new_items, existing_items)
    def send_email(self, new_listings, existing_listings):
        server = os.getenv("SMTP_SERVER", "smtp.gmail.com")
        port = int(os.getenv("SMTP_PORT", 587))
        user = os.getenv("SMTP_USERNAME")
        password = os.getenv("SMTP_PASSWORD")
        to_email = os.getenv("RECIPIENT_EMAIL")

        if not all([user, password, to_email]):
            logger.warning("Chybí SMTP údaje v .env.")
            return False

        loc_name = self.config.get("lokalita", {}).get("nazev", "Pernink")
        subject = f"Nové pozemky: {loc_name} ({len(new_listings)} ks)"

        def _attach_image(msg_root, image_url):
            if not image_url:
                return None
            try:
                resp = requests.get(image_url, timeout=15)
                resp.raise_for_status()
                content_type = resp.headers.get("Content-Type", "")
                if not content_type.startswith("image/"):
                    return None
                subtype = content_type.split("/", 1)[1]
                img = MIMEImage(resp.content, _subtype=subtype)
                cid = f"img_{uuid.uuid4().hex}"
                img.add_header("Content-ID", f"<{cid}>")
                img.add_header("Content-Disposition", "inline", filename=f"{cid}.{subtype}")
                msg_root.attach(img)
                return cid
            except Exception as e:
                logger.warning(f"Nepodařilo se stáhnout obrázek: {image_url} ({e})")
                return None

        def generate_html_block(item, is_new=False, image_cid=None):
            color = "#007bff" if is_new else "#555"
            bg = "#e8f4ff" if is_new else "#ffffff"
            date_label = "Právě nalezeno" if is_new else f"Nalezeno: {item.get('date_found', '')[:10]}"
            area_display = f"{item['area']:,.0f}".replace(",", " ") if item['area'] > 0 else "Neznámá"
            dist_display = f"{item['distance_km']} km" if item.get('distance_km') else ""
            img_html = ""
            if image_cid:
                img_html = (
                    "<div style='margin:8px 0;'>"
                    f"<img src='cid:{image_cid}' alt='Fotka' "
                    "style='max-width:100%; height:auto; border-radius:4px; display:block;'>"
                    "</div>"
                )

            return f"""
            <div style='background-color: {bg}; border-bottom:1px solid #ccc; padding:12px; margin-bottom:10px; border-radius: 5px;'>
                <div style="font-size: 12px; color: #888; margin-bottom: 4px;">{date_label}</div>
                <a href='{item['url']}' style='font-size:18px; font-weight:bold; color: {color}; text-decoration: none;'>{item['title']}</a><br>
                {img_html}
                <div style='margin-top: 5px; color: #333;'>
                    <b>Lokalita:</b> {item['locality']} {f'({dist_display})' if dist_display else ''}<br>
                    <b>Cena:</b> {item['price_text']} | <b>Plocha:</b> {area_display} m²<br>
                </div>
            </div>
            """

        msg = MIMEMultipart("related")
        msg["Subject"] = str(Header(subject, "utf-8"))
        msg["From"] = user
        msg["To"] = to_email
        msg_alt = MIMEMultipart("alternative")
        msg.attach(msg_alt)

        try:
            html_content = "<html><head><meta charset='utf-8'></head><body style='font-family: Arial, sans-serif;'>"
            html_content += f"<h2 style='color: #2c3e50; border-bottom: 2px solid #2c3e50;'>Nově přidané ({len(new_listings)})</h2>"
            if not new_listings:
                html_content += "<p style='color:#666; margin:8px 0 12px;'>Žádné nové inzeráty.</p>"
            for l in new_listings:
                cid = _attach_image(msg, l.get("image_url"))
                html_content += generate_html_block(l, is_new=True, image_cid=cid)

            if existing_listings:
                existing_listings.sort(key=lambda x: x.get('date_found', ''), reverse=True)
                html_content += f"<br><h2 style='color: #7f8c8d; border-bottom: 1px solid #7f8c8d;'>Dříve nalezené ({len(existing_listings)})</h2>"
                for l in existing_listings:
                    cid = _attach_image(msg, l.get("image_url"))
                    html_content += generate_html_block(l, is_new=False, image_cid=cid)

            html_content += "<br><p style='font-size: 11px; color: #aaa;'>Generováno automaticky.</p></body></html>"

            msg_alt.attach(MIMEText(html_content, "html", "utf-8"))

            with smtplib.SMTP(server, port) as s:
                s.starttls()
                s.login(user, password)
                s.send_message(msg)
            logger.info(f"E-mail odeslán na {to_email}")
            return True
        except Exception as e:
            logger.error(f"Chyba emailu: {e}")
            return False

    def run(self):
        logger.info("=" * 60)
        logger.info("--- START ---")

        loc = self.config.get("lokalita", {})
        logger.info(
            f"Konfigurace: {loc.get('nazev', '?')}, "
            f"rádius {loc.get('vzdalenost_km', 0)} km, "
            f"region_id={loc.get('region_id', '-')}, "
            f"district_id={loc.get('district_id', '-')}"
        )

        items = self.fetch_listings()
        if items:
            self.process_and_notify(items)
        else:
            logger.info("Žádné inzeráty dle filtru.")
        logger.info("--- KONEC ---")


if __name__ == "__main__":
    # Guard against running outside the project's virtual environment.
    in_venv = (getattr(sys, "base_prefix", sys.prefix) != sys.prefix) or bool(os.getenv("VIRTUAL_ENV"))
    if not in_venv:
        print(
            "Chyba: Tento skript má být spuštěn z virtuálního prostředí.\n"
            "Použijte:\n"
            "  .\\venv\\Scripts\\python.exe sreality_scraper.py\n"
            "nebo:\n"
            "  .\\venv\\Scripts\\activate\n"
            "  python sreality_scraper.py"
        )
        raise SystemExit(1)

    SrealityMonitor().run()
