#!/bin/bash
# =============================================================
#  Sreality Monitor - Instalační skript
#  Vytvoří virtuální prostředí a nainstaluje závislosti.
# =============================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=============================================="
echo "  Sreality Monitor - Instalace"
echo "=============================================="
echo

# 1. Kontrola Pythonu
echo "[1/4] Kontrola Pythonu..."
if command -v python3 &>/dev/null; then
    PYTHON=python3
elif command -v python &>/dev/null; then
    PYTHON=python
else
    echo "CHYBA: Python 3 nebyl nalezen. Nainstalujte Python 3.6+."
    exit 1
fi

PY_VERSION=$($PYTHON --version 2>&1)
echo "       Nalezen: $PY_VERSION"

# 2. Vytvoření virtuálního prostředí
echo "[2/4] Vytváření virtuálního prostředí..."
if [ -d "venv" ]; then
    echo "       Virtuální prostředí již existuje."
else
    $PYTHON -m venv venv
    echo "       Vytvořeno: venv/"
fi

# 3. Instalace závislostí
echo "[3/4] Instalace závislostí..."
source venv/bin/activate

pip install --upgrade pip --quiet
pip install \
    requests>=2.28.0 \
    python-dotenv>=0.19.0 \
    --quiet

echo "       Závislosti nainstalovány."

# 4. Konfigurace
echo "[4/4] Kontrola konfigurace..."
if [ ! -f ".env" ]; then
    if [ -f ".env.example" ]; then
        cp .env.example .env
        echo "       Vytvořen .env z .env.example"
        echo "       ⚠  DŮLEŽITÉ: Upravte .env soubor s vašimi údaji!"
    else
        echo "       ⚠  Soubor .env.example nenalezen."
    fi
else
    echo "       Soubor .env již existuje."
fi

echo
echo "=============================================="
echo "  Instalace dokončena!"
echo "=============================================="
echo
echo "Další kroky:"
echo "  1. Upravte konfiguraci:   nano .env"
echo "  2. Spusťte test:          source venv/bin/activate && python3 run_check.py"
echo "  3. Spusťte scheduler:     source venv/bin/activate && python3 scheduler.py"
echo
