#!/usr/bin/env python3
"""
Sreality Monitor - Scheduler pro automatické spouštění.

Spouští kontrolu Sreality každý den v nastavený čas
(definovaný v .env souboru pomocí SCHEDULE_HOUR a SCHEDULE_MINUTE).
"""

import os
import sys
import time
import logging
import signal
from datetime import datetime, timedelta
from pathlib import Path
from dotenv import load_dotenv

# Načtení konfigurace
load_dotenv()

# Nastavení loggování
BASE_DIR = Path(__file__).resolve().parent
LOG_FILE = BASE_DIR / "scheduler.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)

# Globální flag pro graceful shutdown
running = True


def signal_handler(signum, frame):
    """Zpracování signálů pro čisté ukončení."""
    global running
    logger.info("Přijat signál k ukončení (%s). Ukončuji scheduler...", signum)
    running = False


signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)


def get_schedule_time():
    """
    Načtení plánovaného času z konfigurace.

    Returns:
        tuple: (hodina, minuta) nebo (9, 0) jako výchozí hodnota.
    """
    try:
        hour = int(os.getenv("SCHEDULE_HOUR", "9"))
        minute = int(os.getenv("SCHEDULE_MINUTE", "0"))
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError
        return hour, minute
    except (ValueError, TypeError):
        logger.warning(
            "Neplatný čas v konfiguraci. Používám výchozí hodnotu 9:00."
        )
        return 9, 0


def get_next_run_time(hour, minute):
    """
    Výpočet času příštího spuštění.

    Args:
        hour: Hodina spuštění (0-23).
        minute: Minuta spuštění (0-59).

    Returns:
        datetime: Čas příštího spuštění.
    """
    now = datetime.now()
    next_run = now.replace(hour=hour, minute=minute, second=0, microsecond=0)

    # Pokud je plánovaný čas dnes už pryč, naplánovat na zítra
    if next_run <= now:
        next_run += timedelta(days=1)

    return next_run


def run_check():
    """Spuštění kontroly Sreality."""
    try:
        from sreality_scraper import SrealityMonitor

        logger.info("Spouštím kontrolu Sreality...")
        monitor = SrealityMonitor()
        monitor.run()
        logger.info("Kontrola dokončena.")
    except ImportError as e:
        logger.error("Nelze importovat SrealityMonitor: %s", e)
    except Exception as e:
        logger.error("Chyba při kontrole: %s", e, exc_info=True)


def main():
    """Hlavní smyčka scheduleru."""
    hour, minute = get_schedule_time()

    logger.info("=" * 60)
    logger.info("Sreality Monitor - Scheduler spuštěn")
    logger.info("Plánovaný čas kontroly: %02d:%02d", hour, minute)
    logger.info("PID: %d", os.getpid())
    logger.info("=" * 60)

    while running:
        next_run = get_next_run_time(hour, minute)
        wait_seconds = (next_run - datetime.now()).total_seconds()

        logger.info(
            "Příští kontrola: %s (za %.0f minut)",
            next_run.strftime("%d.%m.%Y %H:%M"),
            wait_seconds / 60,
        )

        # Čekání s pravidelnou kontrolou (každých 30 s)
        while running and datetime.now() < next_run:
            sleep_time = min(30, (next_run - datetime.now()).total_seconds())
            if sleep_time > 0:
                time.sleep(sleep_time)

        if not running:
            break

        # Spuštění kontroly
        run_check()

        # Krátká pauza, aby se nepustilo dvakrát ve stejnou minutu
        time.sleep(61)

    logger.info("Scheduler ukončen.")


if __name__ == "__main__":
    main()
