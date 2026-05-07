#!/usr/bin/env python3
"""
Sreality API Diagnostika — zjistí správné parametry pro filtrování lokality.

Spusťte: python debug_api.py

Skript postupně otestuje:
1. Suggest API — přeloží "Pernink" na entity_id
2. Různé kombinace locality parametrů
3. Zjistí, která kombinace skutečně filtruje výsledky
"""

import requests
import json
import sys
import time

BASE_API = "https://www.sreality.cz/api/cs/v2/estates"
SUGGEST_API = "https://www.sreality.cz/api/cs/v2/suggest"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json",
    "Accept-Language": "cs-CZ,cs;q=0.9",
    "Referer": "https://www.sreality.cz/",
}

# Základní parametry (bez lokality) — pozemky, prodej, bydlení+zahrady
BASE_PARAMS = {
    "category_main_cb": "3",
    "category_type_cb": "1",
    "category_sub_cb": "19|16",
    "czk_price_summary_order2": "0|2000000",
    "usable_area": "0|600",
    "per_page": "5",
    "page": "1",
    "sort": "0",
    "tms": str(int(time.time())),
}


def api_call(params, label):
    """Zavolá API a vrátí počet výsledků."""
    try:
        r = requests.get(BASE_API, params=params, headers=HEADERS, timeout=15)
        r.raise_for_status()
        data = r.json()
        total = data.get("result_size", -1)
        estates = data.get("_embedded", {}).get("estates", [])

        # Ukáž lokality prvních výsledků
        localities = [e.get("locality", "?") for e in estates[:3]]
        loc_str = " | ".join(localities) if localities else "(žádné)"

        print(f"  [{label}] → {total} výsledků")
        if total > 0:
            print(f"    Ukázka: {loc_str}")
        return total
    except Exception as e:
        print(f"  [{label}] → CHYBA: {e}")
        return -1


def test_suggest_api():
    """Test Suggest API — získání entity_id pro Pernink."""
    print("=" * 70)
    print("1. SUGGEST API — překlad 'Pernink' na entity_id")
    print("=" * 70)

    try:
        r = requests.get(
            SUGGEST_API,
            params={"phrase": "Pernink", "scope": "locality"},
            headers=HEADERS,
            timeout=15,
        )
        r.raise_for_status()
        data = r.json()

        print(f"\n  HTTP {r.status_code}")
        print(f"\n  === CELÁ ODPOVĚĎ (pro analýzu) ===")
        print(json.dumps(data, indent=2, ensure_ascii=False)[:3000])

        # Zkusíme najít entity_id
        found_ids = []
        _find_ids(data, "Pernink", found_ids)

        if found_ids:
            print(f"\n  === NALEZENÁ ID pro 'Pernink' ===")
            for item in found_ids:
                print(f"    {item}")
        else:
            print("\n  ⚠ Žádné entity_id nenalezeno v odpovědi!")

        return data, found_ids

    except Exception as e:
        print(f"\n  CHYBA: {e}")
        return None, []


def _find_ids(obj, name, results, path=""):
    """Rekurzivně hledá entity ID v JSON odpovědi."""
    if isinstance(obj, dict):
        # Kontrola jestli tento dict obsahuje jméno + id
        obj_name = obj.get("name", obj.get("label", obj.get("value", "")))
        obj_id = obj.get("id", obj.get("entity_id", obj.get("entityId")))
        obj_type = obj.get("type", obj.get("entity_type", obj.get("entityType", "")))

        if obj_id and name.lower() in str(obj_name).lower():
            results.append({
                "name": obj_name,
                "id": obj_id,
                "type": obj_type,
                "path": path,
            })

        for k, v in obj.items():
            _find_ids(v, name, results, f"{path}.{k}")

    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            _find_ids(item, name, results, f"{path}[{i}]")


def test_locality_params(suggest_ids):
    """Testuje různé kombinace locality parametrů."""
    print("\n" + "=" * 70)
    print("2. TEST LOCALITY PARAMETRŮ — která kombinace filtruje správně?")
    print("=" * 70)
    print("   (Pernink má ~50 obyvatel, okolí 5km zahrnuje jen pár obcí)")
    print("   Pokud vidíte > 100 výsledků, filtr NEFUNGUJE.\n")

    # Test 0: Bez lokality (baseline)
    print("--- Bez lokality (celá ČR) ---")
    baseline = api_call(BASE_PARAMS, "BEZ LOKALITY")
    time.sleep(0.5)

    # Test 1: Původní parametry (entity_id=1275)
    print("\n--- entity_id=1275 z webové URL ---")
    p = {**BASE_PARAMS}
    p["locality_entity_id"] = "1275"
    p["locality_entity_type"] = "municipality"
    p["locality_region_distance"] = "5"
    r1 = api_call(p, "entity_id=1275, distance=5")
    time.sleep(0.5)

    # Test 2: entity_id=1275 BEZ distance
    print("\n--- entity_id=1275 BEZ vzdálenosti ---")
    p2 = {**BASE_PARAMS}
    p2["locality_entity_id"] = "1275"
    p2["locality_entity_type"] = "municipality"
    r2 = api_call(p2, "entity_id=1275, no distance")
    time.sleep(0.5)

    # Test 3: locality_region_id místo locality_entity_id
    print("\n--- locality_region_id=1275 ---")
    p3 = {**BASE_PARAMS}
    p3["locality_region_id"] = "1275"
    r3 = api_call(p3, "region_id=1275")
    time.sleep(0.5)

    # Test 4: region + region-typ (jako webová URL)
    print("\n--- region=Pernink (jako webový formulář) ---")
    p4 = {**BASE_PARAMS}
    p4["region"] = "Pernink"
    p4["region-typ"] = "municipality"
    p4["vzdalenost"] = "5"
    r4 = api_call(p4, "region=Pernink, vzdalenost=5")
    time.sleep(0.5)

    # Test 5: district_id (Karlovy Vary = 3407 typicky)
    print("\n--- locality_district_id=3407 (okres Karlovy Vary) ---")
    p5 = {**BASE_PARAMS}
    p5["locality_district_id"] = "3407"
    r5 = api_call(p5, "district_id=3407")
    time.sleep(0.5)

    # Test 6: S ID z Suggest API (pokud máme)
    for sid in suggest_ids[:3]:
        print(f"\n--- Suggest API ID: {sid['id']} (typ: {sid['type']}) ---")
        p6 = {**BASE_PARAMS}
        p6["locality_entity_id"] = str(sid["id"])
        p6["locality_entity_type"] = str(sid.get("type", "municipality"))
        r6 = api_call(p6, f"suggest_id={sid['id']}")
        time.sleep(0.3)

        # Zkusit i s distance
        p6d = {**p6}
        p6d["locality_region_distance"] = "5"
        api_call(p6d, f"suggest_id={sid['id']} + distance=5")
        time.sleep(0.3)

    # Výsledné shrnutí
    print("\n" + "=" * 70)
    print("3. SHRNUTÍ")
    print("=" * 70)
    print(f"\n  Baseline (celá ČR): {baseline}")
    print(f"  entity_id=1275 + distance=5: {r1}")
    print(f"  entity_id=1275 (bez distance): {r2}")
    print(f"  locality_region_id=1275: {r3}")
    print(f"  region=Pernink: {r4}")
    print(f"  district_id=3407: {r5}")

    if r1 == baseline:
        print("\n  ⚠ entity_id=1275 NEFUNGUJE — API ho ignoruje!")
    if r2 < baseline and r2 > 0:
        print("\n  ✓ entity_id=1275 BEZ distance funguje!")
    if r3 < baseline and r3 > 0:
        print("\n  ✓ locality_region_id=1275 funguje!")
    if r4 < baseline and r4 > 0:
        print("\n  ✓ region=Pernink funguje!")


def test_network_tab_capture():
    """Návod jak zachytit skutečné API volání z prohlížeče."""
    print("\n" + "=" * 70)
    print("4. ALTERNATIVNÍ POSTUP — zachycení API z prohlížeče")
    print("=" * 70)
    print("""
  Pokud žádný test nahoře nefungoval, zachyťte skutečný API request:

  1. Otevřete Chrome → F12 → záložka Network
  2. Přejděte na: https://www.sreality.cz/hledani/prodej/pozemky/stavebni-parcely,zahrady?region=Pernink&region-id=1275&region-typ=municipality&vzdalenost=5
  3. V Network filtrujte "estates" nebo "api"
  4. Klikněte na request → záložka "Headers" → "Request URL"
  5. Zkopírujte CELOU URL a pošlete mi ji

  Tím získáme přesné parametry, které Sreality frontend posílá na API.
""")


if __name__ == "__main__":
    print()
    print("╔══════════════════════════════════════════════════════════════════╗")
    print("║         SREALITY API DIAGNOSTIKA — Locality parametry          ║")
    print("╚══════════════════════════════════════════════════════════════════╝")
    print()

    data, suggest_ids = test_suggest_api()
    test_locality_params(suggest_ids)
    test_network_tab_capture()

    print("\nDiagnostika dokončena. Výstup výše zkopírujte a pošlete mi ho.")
    print()
