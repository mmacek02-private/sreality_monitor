#!/usr/bin/env python3
"""
Diagnostika Sreality API — testuje různé parametry pro filtrování lokality.

Spusť: python diagnostika_api.py

Otestuje:
1. Bez locality filtru (celá ČR) — baseline
2. locality_region_id (Karlovarský kraj)
3. locality_district_id (okres Karlovy Vary)
4. locality_district_id (okres Sokolov - sousední)
5. locality_entity_id (Pernink obec)

U každého zobrazí počet výsledků a ukázkové lokality.
Pokud region/district funguje, uvidíš dramaticky méně výsledků než baseline.
"""

import requests
import json
import time

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json",
    "Referer": "https://www.sreality.cz/",
})

# Společné parametry (pozemky k bydlení + zahrady, prodej, do 2M, do 600m²)
BASE = {
    "category_main_cb": "3",
    "category_type_cb": "1",
    "category_sub_cb": "19,16",
    "per_page": "5",
    "page": "1",
    "czk_price_summary_order2": "0|2000000",
    "usable_area": "0|600",
}

TESTS = [
    ("1. BEZ FILTRU (celá ČR — baseline)", {}),
    ("2. locality_region_id=10 (Karlovarský kraj)", {"locality_region_id": "3"}),
    ("3. locality_district_id=3401 (okres Karlovy Vary)", {"locality_district_id": "3401"}),
    ("4. locality_district_id=3404 (okres Sokolov)", {"locality_district_id": "3404"}),
    ("5. locality_entity_id=1275 (Pernink obec)", {"locality_entity_id": "1275", "locality_entity_type": "municipality"}),
    ("6. region_entity_id=1275 (alt. pokus)", {"region_entity_id": "1275", "region_entity_type": "municipality"}),
    ("7. locality_district_id=3401 + 3404 (oba okresy)", {"locality_district_id": "3401|3404"}),
]

print("=" * 70)
print("DIAGNOSTIKA: Který API parametr skutečně filtruje?")
print("=" * 70)

baseline_count = None

for label, extra in TESTS:
    params = {**BASE, **extra}
    try:
        url = "https://www.sreality.cz/api/cs/v2/estates"
        resp = session.get(url, params=params, timeout=15)
        data = resp.json()
        total = data.get("result_size", "?")
        estates = data.get("_embedded", {}).get("estates", [])

        if baseline_count is None:
            baseline_count = total

        # Zhodnocení
        if isinstance(total, int) and isinstance(baseline_count, int):
            if total < baseline_count * 0.5:
                status = "✅ FUNGUJE — výrazně méně výsledků!"
            elif total == baseline_count:
                status = "❌ NEFUNGUJE — stejný počet jako celá ČR"
            else:
                status = "⚠️  Mírný rozdíl"
        else:
            status = ""

        locs = [e.get("locality", "?")[:50] for e in estates[:3]]

        print(f"\n{label}")
        print(f"  Výsledků: {total}  {status}")
        print(f"  Ukázka lokalit: {locs}")

    except Exception as e:
        print(f"\n{label}")
        print(f"  CHYBA: {e}")

    time.sleep(0.5)

print("\n" + "=" * 70)
print("ZÁVĚR:")
print("Pokud test 2 nebo 3 má výrazně méně výsledků než test 1,")
print("tak daný parametr FUNGUJE a scraper ho může používat.")
print("Pokud všechny testy vrací stejný počet, API ignoruje locality filtry")
print("a musíme stahovat vše a filtrovat lokálně dle GPS.")
print("=" * 70)

# Bonusový test: Kolik inzerátů je skutečně v okolí Perninku
print("\n--- BONUS: Kontrola GPS vzdáleností (prvních 60 výsledků) ---")
import math

def haversine(lat1, lon1, lat2, lon2):
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))

PERNINK_LAT, PERNINK_LON = 50.3936, 12.7742

# Stáhneme 60 výsledků s nejlepším filtrem
best_params = {**BASE, "per_page": "60", "locality_district_id": "3401"}
try:
    resp = session.get("https://www.sreality.cz/api/cs/v2/estates", params=best_params, timeout=15)
    data = resp.json()
    estates = data.get("_embedded", {}).get("estates", [])

    within_5km = 0
    within_15km = 0
    for e in estates:
        gps = e.get("gps", {})
        lat, lon = gps.get("lat"), gps.get("lon")
        if lat and lon:
            d = haversine(PERNINK_LAT, PERNINK_LON, lat, lon)
            if d <= 5:
                within_5km += 1
                print(f"  ✅ {d:.1f} km — {e.get('locality', '?')}")
            elif d <= 15:
                within_15km += 1

    print(f"\n  Ze {len(estates)} inzerátů: {within_5km} do 5 km, {within_15km} do 15 km od Perninku")
except Exception as e:
    print(f"  CHYBA: {e}")
