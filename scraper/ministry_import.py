"""Εισαγωγή των εβδομαδιαίων δελτίων τύπου του Παρατηρητηρίου του ΥΝΑΝΠ (PDF) στο data/ministry/.
Εκτέλεση: python -m scraper.ministry_import [αρχεία.pdf ...]   (χωρίς ορίσματα κατεβάζει τη λίστα URLS)
Χρειάζεται το pdftotext (poppler-utils)."""
import csv
import datetime as dt
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests

from .routes import ROUTES

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "ministry"
CDX = "https://web.archive.org/cdx/search/cdx"
# Το site του υπουργείου μπλοκάρει τους servers του GitHub, οπότε τα PDF κατεβαίνουν από το Wayback Machine.
# Γνωστά στιγμιότυπα (εφεδρική λίστα όταν το CDX API του Wayback δεν απαντά)
KNOWN_SNAPSHOTS = [
    ("20241104221457", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2024/10/DeltioTypouParatTimon38E-1.pdf"),
    ("20241104221442", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2024/10/DeltioTypouParatTimon39E.pdf"),
    ("20241104221449", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2024/10/DeltioTypouParatTimon40E.pdf"),
    ("20241104221530", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2024/10/DeltioTypouParatTimon41E.pdf"),
    ("20241208115502", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2024/11/DeltioTypou47Evd.pdf"),
    ("20241107024247", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2024/11/DeltioTypouParatTimon42E.pdf"),
    ("20241107024248", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2024/11/DeltioTypouParatTimon43E.pdf"),
    ("20241128103540", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2024/11/DeltioTypouParatTimon44E.pdf"),
    ("20241128102659", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2024/11/DeltioTypouParatTimon45E.pdf"),
    ("20241128101952", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2024/11/DeltioTypouParatTimon46E.pdf"),
    ("20250214005521", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2024/12/DeltioTypou48Evd.pdf"),
    ("20250214002939", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2024/12/DeltioTypou49Week.pdf"),
    ("20250214015851", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2024/12/DeltioTypou51Week.pdf"),
    ("20250214021505", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2024/12/DeltioTypouNoe2024.pdf"),
    ("20250214024129", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2024/12/DeltioTypouWeek50.pdf"),
    ("20250214014709", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/01/DeltioTypou2H2025.pdf"),
    ("20250214015930", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/01/DeltioTypou52Week.pdf"),
    ("20250214025602", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/01/DeltioTypouDek2024.pdf"),
    ("20250117150204", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/01/DeltioTypouDek24Ian25.pdf"),
    ("20250214015449", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/01/DeltioTypouParatTimon3E2025.pdf"),
    ("20250214023440", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/01/DeltioTypouParatTimon4E2025.pdf"),
    ("20250430124304", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/02/DeltioTypou8W25.pdf"),
    ("20250430123358", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/02/DeltioTypouParatTim07W2025.pdf"),
    ("20250430140556", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/02/DeltioTypouParatTimon5E2025.pdf"),
    ("20250430124121", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/02/DeltioTypouParatTimon6E2025.pdf"),
    ("20250430133659", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/02/DeltioTypouParatTimonIanouarios2025.pdf"),
    ("20250430133537", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/03/DeltioTypou27032512Week.pdf"),
    ("20250430141945", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/03/DeltioTypou9W25.pdf"),
    ("20250430132240", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/03/DeltioTypouParatTimonFeb2025.pdf"),
    ("20250430140443", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/03/DeltioTypouW10Mar25.pdf"),
    ("20250430123617", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/03/DeltioTypouW11Mar25.pdf"),
    ("20250523203229", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/04/DeltioTypou15week220425.pdf"),
    ("20250426074252", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/04/DeltioTypou16week240425.pdf"),
    ("20250430135918", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/04/DeltioTypouMarch2025.pdf"),
    ("20250430133133", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/04/DeltioTypouWeek13.pdf"),
    ("20250430133619", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/04/DeltioTypouWeek14.pdf"),
    ("20250803172908", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/05/DeltioTypou17week240425.pdf"),
    ("20250803184555", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/05/DeltioTypou19Week160525.pdf"),
    ("20250803175312", "https://passengersynanp.yna.gov.gr/wp-content/uploads/2025/05/DeltioTypou20Week230525.pdf"),
]
FIELDS = ["week", "week_start", "week_end", "route_id", "source_no", "route", "category",
          "economy_eur", "economy_yoy_pct", "car_eur", "car_yoy_pct"]
TOKEN = re.compile(r"€\s*[\d.,]+|-?\d+,\d+|(?<!\S)[-–](?!\S)")
ROW = re.compile(r"^\s*(\d{1,2})\s+(.+?)\s{2,}(.*)$")
DATES = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})\s+έως(?:\s+και)?\s+(\d{2})\.(\d{2})\.(\d{4})")


def _key(name: str) -> str:
    return name.replace("ΑΙΔΗΨΟΣ", "ΑΙΔΗΨΟ").replace("–", "-").replace(" ", "")


# Η λίστα συνδέσεων του υπουργείου άλλαξε τον Απρίλιο 2025, γι' αυτό η αντιστοίχιση γίνεται με το όνομα.
ROUTE_BY_NAME = {_key(n): i for i, n, _, _ in ROUTES}


def num(x: str) -> str:
    x = x.replace("€", "").strip()
    if x in ("-", "–", ""):
        return ""
    return x.replace(".", "").replace(",", ".")


def parse_text(txt: str) -> list[dict]:
    rows = []
    sections = re.split(r"\(\s*Ταχύπλοα\s*\)", txt, maxsplit=1)
    for cat, part in zip(("CV", "HS"), sections):
        m = DATES.search(part)
        if not m:
            continue
        start = dt.date(int(m[3]), int(m[2]), int(m[1]))
        end = dt.date(int(m[6]), int(m[5]), int(m[4]))
        iso = start.isocalendar()
        week = f"{iso.year}-W{iso.week:02d}"
        for line in part.splitlines():
            r = ROW.match(line)
            if not r or not (1 <= int(r[1]) <= 40):
                continue
            toks = TOKEN.findall(r[3])
            if len(toks) != 4:
                print(f"  παράλειψη γραμμής: {line.strip()[:80]}", file=sys.stderr)
                continue
            rows.append({"week": week, "week_start": start.isoformat(), "week_end": end.isoformat(),
                         "route_id": ROUTE_BY_NAME.get(_key(r[2].strip()), ""), "source_no": int(r[1]),
                         "route": r[2].strip().replace("–", "-"), "category": cat,
                         "economy_eur": num(toks[0]), "economy_yoy_pct": num(toks[1]),
                         "car_eur": num(toks[2]), "car_yoy_pct": num(toks[3])})
    return rows


def import_pdf(path: Path) -> int:
    txt = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, check=True).stdout
    rows = parse_text(txt)
    if rows and (dt.date.fromisoformat(rows[0]["week_end"]) - dt.date.fromisoformat(rows[0]["week_start"])).days > 7:
        print(f"{path.name}: μηνιαίο δελτίο, παράλειψη")
        return 0
    if not rows:
        print(f"{path.name}: δεν βρέθηκαν γραμμές", file=sys.stderr)
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / f"{rows[0]['week']}.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"{path.name}: {rows[0]['week']} ({rows[0]['week_start']}), {len(rows)} γραμμές")
    return len(rows)


def main(args):
    if args:
        for a in args:
            import_pdf(Path(a))
        return
    s = requests.Session()
    s.headers["User-Agent"] = "ferry-price-observatory/1.0"
    try:
        snaps = cdx_snapshots(s)
    except Exception as e:
        print(f"CDX μη διαθέσιμο ({e}), χρήση γνωστής λίστας", file=sys.stderr)
        snaps = KNOWN_SNAPSHOTS
    _download(s, snaps)


def cdx_snapshots(s):
    r = s.get(CDX, params={"url": "passengersynanp.yna.gov.gr/wp-content/uploads/", "matchType": "prefix",
                           "output": "json", "fl": "timestamp,original", "filter": "statuscode:200",
                           "collapse": "urlkey", "limit": 5000}, timeout=180)
    r.raise_for_status()
    snaps = [x for x in r.json()[1:] if x[1].lower().endswith(".pdf")
             and re.search(r"deltio|%CE%94%CE%95%CE%9B%CE%A4%CE%99%CE%9F", x[1], re.I)]
    print(f"{len(snaps)} αρχειοθετημένα δελτία στο Wayback")
    return [tuple(x) for x in snaps]


def _download(s, snaps):
    with tempfile.TemporaryDirectory() as d:
        for ts, url in snaps:
            p = Path(d) / Path(url).name[-80:]
            for attempt in range(3):
                try:
                    resp = s.get(f"https://web.archive.org/web/{ts}id_/{url}", timeout=120)
                    resp.raise_for_status()
                    p.write_bytes(resp.content)
                    import_pdf(p)
                    break
                except Exception as e:
                    print(f"{Path(url).name}: ΣΦΑΛΜΑ {e}", file=sys.stderr)
                    time.sleep(10)
            time.sleep(2)


if __name__ == "__main__":
    main(sys.argv[1:])
