"""Ανάκτηση ιστορικών τιμών (από Ιούνιο 2026) από αρχειοθετημένες σελίδες διαδρομών της Ferryhopper στο Wayback Machine.
Κάθε σελίδα δείχνει «τιμές από» (χαμηλότερη τιμή όλων των πλοίων) για 1 ενήλικα και 2 ενήλικες + 1 αυτοκίνητο, ανά κατεύθυνση.
Εκτέλεση: python -m scraper.wayback_backfill [YYYYMM_από] (προεπιλογή 202606)"""
import csv
import html
import re
import sys
import time
from pathlib import Path

import requests

from .routes import ROUTES

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "wayback" / "ferryhopper_route_pages.csv"
CDX = "https://web.archive.org/cdx/search/cdx"
S = requests.Session()
S.headers["User-Agent"] = "ferry-price-observatory/1.0"

# Λέξεις του slug -> λιμάνι (ελληνικό όνομα όπως στο routes.py)
TOKENS = {
    "piraeus": "ΠΕΙΡΑΙΑΣ", "rafina": "ΡΑΦΗΝΑ", "lavrio": "ΛΑΥΡΙΟ", "heraklion": "ΗΡΑΚΛΕΙΟ", "iraklio": "ΗΡΑΚΛΕΙΟ",
    "santorini": "ΘΗΡΑ", "thira": "ΘΗΡΑ", "fira": "ΘΗΡΑ", "corfu": "ΚΕΡΚΥΡΑ", "igoumenitsa": "ΗΓΟΥΜΕΝΙΤΣΑ",
    "mykonos": "ΜΥΚΟΝΟΣ", "naxos": "ΝΑΞΟΣ", "paros": "ΠΑΡΟΣ", "syros": "ΣΥΡΟΣ", "tinos": "ΤΗΝΟΣ", "andros": "ΑΝΔΡΟΣ",
    "milos": "ΜΗΛΟΣ", "kos": "ΚΩΣ", "rhodes": "ΡΟΔΟΣ", "rodos": "ΡΟΔΟΣ", "samos": "ΣΑΜΟΣ", "lesvos": "ΜΥΤΙΛΗΝΗ",
    "mytilene": "ΜΥΤΙΛΗΝΗ", "chios": "ΧΙΟΣ", "chania": "ΧΑΝΙΑ", "aegina": "ΑΙΓΙΝΑ", "hydra": "ΥΔΡΑ",
    "spetses": "ΣΠΕΤΣΕΣ", "volos": "ΒΟΛΟΣ", "skiathos": "ΣΚΙΑΘΟΣ", "skopelos": "ΣΚΟΠΕΛΟΣ", "kea": "ΚΕΑ",
    "kythnos": "ΚΥΘΝΟΣ", "zakynthos": "ΖΑΚΥΝΘΟΣ", "kyllini": "ΚΥΛΛΗΝΗ", "sami": "ΣΑΜΗ", "astakos": "ΑΣΤΑΚΟΣ",
    "patras": "ΠΑΤΡΑ", "patra": "ΠΑΤΡΑ", "kasos": "ΚΑΣΟΣ", "marmari": "ΜΑΡΜΑΡΙ", "thassos": "ΘΑΣΟΣ",
    "keramoti": "ΚΕΡΑΜΩΤΗ", "kavala": "ΚΑΒΑΛΑ", "thessaloniki": "ΘΕΣΣΑΛΟΝΙΚΗ", "aidipsos": "ΑΙΔΗΨΟΣ",
    "edipsos": "ΑΙΔΗΨΟΣ", "arkitsa": "ΑΡΚΙΤΣΑ",
}
IGNORE = {"to", "athens", "ferry", "ferries", "from", "crete", "island", "port"}
BLOCKERS = {"poros", "kefalonia", "glossa", "sitia", "souda", "kissamos", "rethymno", "karlovasi", "lemnos"}
PAIR_TO_ROUTE = {frozenset((a, b)): (rid, a, b) for rid, _, a, b in ROUTES}

FIELDS = ["snapshot", "month", "route_id", "url", "adult_from_ab", "adult_from_ba", "car_from_ab"]
EUR = r"€\s*([\d.,]+)"


def eur(s):
    return float(s.replace(",", "")) if s else None


def route_for(url):
    slug = url.rstrip("/").split("/")[-1].split("?")[0].lower()
    toks = [t for t in slug.split("-") if t and t not in IGNORE]
    if any(t in BLOCKERS for t in toks):
        return None
    ports = [TOKENS[t] for t in toks if t in TOKENS]
    if len(ports) != 2 or len(toks) != 2:
        return None
    hit = PAIR_TO_ROUTE.get(frozenset(ports))
    if not hit:
        return None
    rid, a, b = hit
    return rid, ports[0] == a  # True: η σελίδα είναι προς την κατεύθυνση Α->Β


def text(h):
    h = re.sub(r"<(svg|script|style).*?</\1>", "", h, flags=re.S)
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " | ", h)))


def parse(page):
    out = {}
    m = re.search(r'<table[^>]*class="prices-table__table.*?</table>', page, re.S)
    if m:
        rows = re.findall(r"<tr.*?</tr>", m.group(0), re.S)
        vals = [re.findall(EUR, text(r)) for r in rows]
        vals = [v for v in vals if len(v) >= 2]
        if vals:
            out["adult"] = (eur(vals[0][0]), eur(vals[0][1]))
        if len(vals) >= 3:  # 2 ενήλικες + 1 αυτοκίνητο, μείον 2 ενήλικες
            out["car"] = round(eur(vals[2][0]) - 2 * eur(vals[0][0]), 2)
    return out


def cdx(prefix, frm):
    for _ in range(5):
        try:
            r = S.get(CDX, params={"url": prefix, "matchType": "prefix", "from": frm, "output": "json",
                                   "fl": "timestamp,original", "filter": "statuscode:200", "limit": 50000}, timeout=180)
            if r.status_code == 200:
                j = r.json()
                return j[1:] if j else []
            print("CDX", r.status_code, file=sys.stderr)
        except Exception as e:
            print("CDX", e, file=sys.stderr)
        time.sleep(20)
    raise RuntimeError("CDX μη διαθέσιμο")


def main(frm="202606"):
    done = set()
    if OUT.exists():
        with OUT.open() as f:
            done = {(r["snapshot"], r["url"]) for r in csv.DictReader(f)}
    caps = []
    for lang in ("en", "el"):
        caps += cdx(f"www.ferryhopper.com/{lang}/ferry-routes/direct/", frm)
    todo = {}
    for ts, url in caps:
        url = url.split("?")[0]
        hit = route_for(url)
        if hit:
            todo[(ts[:8], hit[0])] = (ts, url, hit)  # μία λήψη ανά σύνδεση και ημέρα
    print(f"{len(caps)} λήψεις, {len(todo)} αφορούν τις 40 συνδέσεις")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    new = not OUT.exists()
    with OUT.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        for (day, rid), (ts, url, (rid, ab)) in sorted(todo.items()):
            if (ts, url) in done:
                continue
            try:
                page = S.get(f"https://web.archive.org/web/{ts}id_/{url}", timeout=120).text
            except Exception as e:
                print(f"{url} {ts}: ΣΦΑΛΜΑ {e}", file=sys.stderr)
                continue
            p = parse(page)
            adult = p.get("adult", (None, None))
            if not ab:
                adult = adult[::-1]
            row = {"snapshot": ts, "month": f"{ts[:4]}-{ts[4:6]}", "route_id": rid, "url": url,
                   "adult_from_ab": adult[0], "adult_from_ba": adult[1], "car_from_ab": p.get("car") if ab else None}
            if adult[0] is None and adult[1] is None:
                continue
            w.writerow(row)
            print(f"{ts[:8]} {rid:02d} {url.split('/')[-1]}: ενήλικας από {adult[0]} / {adult[1]} €, όχημα {row['car_from_ab']}")
            time.sleep(3)


if __name__ == "__main__":
    main(*sys.argv[1:])
