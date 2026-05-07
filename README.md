# Sreality Monitor - Automatizované hledání pozemků

Automatizovaný systém pro denní monitoring nových pozemků na Sreality.cz s e-mailovými upozorněními. Systém vám umožní sledovat nové inzeráty v Perninku a okolí (5 km) do 2 milionů Kč s maximální plochou 600 m².

## Charakteristiky

Sreality Monitor nabízí následující funkce:

- **Automatické hledání**: Denní kontrola nových pozemků podle vašich kritérií
- **Databáze**: Lokální SQLite databáze pro uchování historie inzerátů
- **E-mailová upozornění**: Automatické odeslání e-mailu při objevení nového inzerátu
- **Jednoduché nastavení**: Konfigurace přes .env soubor
- **Flexibilní plánování**: Spuštění v libovolný čas
- **Loggování**: Detailní záznam všech akcí pro diagnostiku

## Požadavky

Systém vyžaduje následující:

- Python 3.6 nebo novější
- Přístup k internetu
- E-mailový účet (doporučeno Gmail)
- Přibližně 50 MB místa na disku

## Instalace

### 1. Klonování nebo stažení projektu

```bash
cd /home/ubuntu/sreality_monitor
```

### 2. Spuštění instalačního skriptu

```bash
bash setup.sh
```

Skript automaticky vytvoří virtuální prostředí a nainstaluje všechny potřebné balíčky.

### 3. Konfigurace

Zkopírujte a upravte konfigurační soubor:

```bash
cp .env.example .env
nano .env
```

Vyplňte následující údaje:

| Proměnná | Popis | Příklad |
| :--- | :--- | :--- |
| `SMTP_SERVER` | SMTP server | smtp.gmail.com |
| `SMTP_PORT` | Port SMTP serveru | 587 |
| `SMTP_USERNAME` | Vaše e-mailová adresa | vas.email@gmail.com |
| `SMTP_PASSWORD` | Heslo nebo App Password | xyzabc123def456 |
| `FROM_EMAIL` | Odesílací e-mail | vas.email@gmail.com |
| `RECIPIENT_EMAIL` | Příjemce upozornění | prijemce@example.com |
| `SCHEDULE_HOUR` | Hodina spuštění (0-23) | 9 |
| `SCHEDULE_MINUTE` | Minuta spuštění (0-59) | 0 |

### Nastavení Gmail

Pokud používáte Gmail, postupujte takto:

1. Přejděte na [Google Account Security](https://myaccount.google.com/security)
2. Vyhledejte "Hesla aplikací" (App Passwords)
3. Vyberte "Mail" a "Windows Computer" (nebo váš systém)
4. Zkopírujte vygenerované heslo
5. Vložte toto heslo do `SMTP_PASSWORD` v .env souboru

## Spuštění

### Ruční spuštění

Pro testování nebo ruční spuštění:

```bash
source venv/bin/activate
python3 run_check.py
```

### Automatické spuštění - Scheduler

Pro spuštění scheduleru, který bude kontrolovat Sreality každý den v nastavený čas:

```bash
source venv/bin/activate
python3 scheduler.py
```

Scheduler poběží na pozadí a bude kontrolovat Sreality v čase definovaném v .env souboru.

### Automatické spuštění - Cron (Linux/Mac)

Pro nastavení automatického spuštění pomocí cronu:

```bash
crontab -e
```

Přidejte následující řádek (spuštění každý den v 9:00):

```
0 9 * * * cd /home/ubuntu/sreality_monitor && source venv/bin/activate && python3 run_check.py >> cron.log 2>&1
```

Změňte cestu `/home/ubuntu/sreality_monitor` na vaši skutečnou cestu k projektu.

### Automatické spuštění - Windows Task Scheduler

1. Otevřete Task Scheduler
2. Vytvořte nový úkol
3. Nastavte spouštěč na denní v 9:00
4. Akce: `python3.exe C:\path\to\sreality_monitor\run_check.py`
5. Pracovní adresář: `C:\path\to\sreality_monitor`

## Struktura projektu

```
sreality_monitor/
├── sreality_scraper.py       # Hlavní scraper a logika monitoringu
├── scheduler.py               # Scheduler pro automatické spouštění
├── run_check.py              # Skript pro ruční spuštění
├── setup.sh                  # Instalační skript
├── .env.example              # Šablona konfigurace
├── .env                      # Vaše konfigurace (vytvořeno během instalace)
├── sreality_listings.db      # SQLite databáze (vytvořeno při prvním spuštění)
├── sreality_monitor.log      # Log soubor
├── scheduler.log             # Log soubor scheduleru
└── README.md                 # Tato dokumentace
```

## Jak to funguje

### Proces monitoringu

1. **Scraping**: Systém se připojí k Sreality.cz a stáhne seznam pozemků podle vašich kritérií
2. **Analýza**: Každý inzerát je analyzován a porovnán s databází
3. **Uložení**: Nové inzeráty jsou uloženy do SQLite databáze
4. **Notifikace**: Pokud jsou nalezeny nové inzeráty, je odeslán e-mail
5. **Označení**: Oznámené inzeráty jsou označeny, aby se znovu neposílaly

### Kritéria hledání

Systém hledá pozemky s následujícími kritérii:

- **Lokalita**: Pernink a okolí (5 km)
- **Typ**: Pozemek k výstavbě/rekreaci
- **Cena**: Do 2 000 000 Kč
- **Plocha**: Maximálně 600 m²
- **Řazení**: Nejnovější inzeráty nejdříve

Tato kritéria lze změnit v souboru `sreality_scraper.py` v metodě `get_search_url()`.

## Řešení problémů

### E-mail se neposílá

1. Zkontrolujte, že jsou všechny údaje v .env souboru správně vyplněny
2. Ověřte připojení k internetu
3. Zkontrolujte log soubor: `cat sreality_monitor.log`
4. Pro Gmail: Ověřte, že máte povoleny "Méně bezpečné aplikace" nebo používáte App Password

### Nový inzerát se neobjevil

1. Zkontrolujte, že kritéria hledání odpovídají vašim požadavkům
2. Spusťte ruční kontrolu: `python3 run_check.py`
3. Zkontrolujte log soubor pro chyby

### Scheduler se nespouští

1. Ověřte, že je scheduler spuštěn: `ps aux | grep scheduler.py`
2. Zkontrolujte log soubor: `cat scheduler.log`
3. Ověřte, že je .env soubor správně nakonfigurován

## Přizpůsobení

### Změna kritérií hledání

Otevřete `sreality_scraper.py` a upravte metodu `get_search_url()`:

```python
def get_search_url(self):
    params = {
        'locality_region_name': 'Pernink',  # Změňte lokalitu
        'locality_region_distance': '5',     # Změňte vzdálenost
        'price_max': '2000000',              # Změňte maximální cenu
        'usable_area_max': '600',            # Změňte maximální plochu
    }
```

### Změna času spuštění

Upravte v .env souboru:

```
SCHEDULE_HOUR=14      # Spuštění v 14:00
SCHEDULE_MINUTE=30    # Spuštění v 14:30
```

### Změna příjemce e-mailu

Upravte v .env souboru:

```
RECIPIENT_EMAIL=novy.email@example.com
```

## Bezpečnost

- **Hesla**: Nikdy nesdílejte svůj .env soubor obsahující hesla
- **Databáze**: Databáze je uložena lokálně a není sdílena
- **Logy**: Logy mohou obsahovat citlivé informace - chraňte je
- **Git**: Pokud používáte Git, přidejte .env do .gitignore

## Podpora a feedback

Pokud narazíte na problém nebo máte návrh na vylepšení, zkontrolujte:

1. Log soubory pro chybové zprávy
2. Tuto dokumentaci pro řešení problémů
3. Ověřte, že máte nejnovější verzi skriptů

## Licence

Tento projekt je poskytován zdarma pro osobní použití.

## Poznámky

- Systém respektuje pravidla Sreality.cz a neposílá příliš mnoho požadavků
- Databáze se automaticky vytvoří při prvním spuštění
- Systém je navržen pro dlouhodobý provoz s minimální údržbou
- Všechny akce jsou zaznamenány v log souborech pro diagnostiku
