#!/usr/bin/env python3
"""
Sreality Monitor - Skript pro ruční spuštění.

Provede jednu kontrolu Sreality.cz a při nalezení nových inzerátů
odešle e-mailové upozornění.
"""

import sys
from pathlib import Path

# Přidání adresáře projektu do cesty
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sreality_scraper import SrealityMonitor


def main():
    """Spuštění jedné kontroly."""
    print("=" * 50)
    print("  Sreality Monitor - Ruční kontrola")
    print("=" * 50)
    print()

    monitor = SrealityMonitor()
    monitor.run()

    print()
    print("Hotovo. Zkontrolujte sreality_monitor.log pro detaily.")


if __name__ == "__main__":
    main()
