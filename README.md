WB SIR 2002 Downloader

Compact utility to collect West Bengal SIR 2002 roll data (districts → polling stations → part metadata).

Main scraper: `src/scraper.py` (contains the `CeoScraper` class).

Setup

1. Create and activate a virtual environment:
```bash
python -m venv venv
source venv/bin/activate
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

Usage

Run the scraper:
```bash
python src/scraper.py
```

What the script does

- Scrapes the roll home page and writes district listings to `data/district_rolls.csv`.
- Visits each district to extract polling stations and writes polling-station + part metadata (including a constructed `pdf_url`) to `data/all_polling_stations.csv`.

Important: the script currently does NOT download the part PDFs. It only constructs and records the PDF URLs in the CSV.

Output

Files are written to `data/`.

Typical outputs:
- `data/district_rolls.csv` — district number, district name, url
- `data/all_polling_stations.csv` — district, polling station, part numbers, locations, and `pdf_url` values

Notes

- Respect `robots.txt` and the website's rate limits. Add delays to avoid overloading the server.
- Use this tool only for lawful, research, or archival purposes.

