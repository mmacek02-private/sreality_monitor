#!/usr/bin/env python3
"""
Diagnostika: Kontrola GPS souřadnic v API odpovědi.
"""

import requests
import json

API_URL = "https://www.sreality.cz/api/cs/v2/estates"

params = {
    "category_main_cb": "3",      # pozemky
    "category_type_cb": "1",      # prodej
    "category_sub_cb": "19,16",   # stavební, zahrady
    "locality_country_id": "112",
    "locality_search_name": "Pernink",
    "locality_entity_id": "1275",
    "locality_entity_type": "municipality",
    "per_page": "20",
    "page": "1",
}

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0",
    "Accept": "application/json",
}

print("=" * 60)
print("DIAGNOSTIKA: GPS souřadnice v Sreality API")
print("=" * 60)
print()

resp = requests.get(API_URL, params=params, headers=headers)
data = resp.json()

total = data.get("result_size", 0)
estates = data.get("_embedded", {}).get("estates", [])

print(f"Celkem výsledků: {total}")
print(f"Na této stránce: {len(estates)}")
print()

# Kontrola GPS v prvních 5 inzerátech
print("=" * 60)
print("KONTROLA GPS SOUŘADNIC")
print("=" * 60)

gps_found = 0
for i, e in enumerate(estates[:10]):
    name = e.get("name", "?")
    locality = e.get("locality", "?")
    gps = e.get("gps", {})
    lat = gps.get("lat") if gps else None
    lon = gps.get("lon") if gps else None
    
    if lat and lon:
        gps_found += 1
        print(f"[{i+1}] ✓ GPS: {lat:.4f}, {lon:.4f}")
        print(f"    {name}")
        print(f"    {locality}")
    else:
        print(f"[{i+1}] ✗ BEZ GPS")
        print(f"    {name}")
        print(f"    {locality}")
    print()

print("=" * 60)
print(f"VÝSLEDEK: {gps_found}/10 inzerátů má GPS souřadnice")
print("=" * 60)

# Ukázka struktury prvního inzerátu
if estates:
    print()
    print("=" * 60)
    print("STRUKTURA PRVNÍHO INZERÁTU (pro analýzu)")
    print("=" * 60)
    first = estates[0]
    print(json.dumps(first, indent=2, ensure_ascii=False)[:2000])
    print("...")
