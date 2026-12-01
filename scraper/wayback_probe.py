"""Διερεύνηση: περιέχουν τα αρχειοθετημένα (Wayback) σελίδες διαδρομών τιμές μέσα στο HTML/JSON;"""
import re
import time

import requests

S = requests.Session()
S.headers["User-Agent"] = "ferry-price-observatory/1.0"
CDX = "https://web.archive.org/cdx/search/cdx"


def cdx(url, match="prefix", frm="202606", to="202612"):
    for _ in range(4):
        try:
            r = S.get(CDX, params={"url": url, "matchType": match, "from": frm, "to": to, "output": "json",
                                   "fl": "timestamp,original", "filter": "statuscode:200", "limit": 20000}, timeout=180)
            if r.status_code == 200:
                j = r.json()
                return j[1:] if j else []
        except Exception as e:
            print("cdx err", e)
        time.sleep(15)
    return []


def dump(ts, url):
    r = S.get(f"https://web.archive.org/web/{ts}id_/{url}", timeout=120)
    t = r.text
    print(f"\n=== {ts} {url} len={len(t)}")
    pats = [r"€\s?\d+[.,]?\d*", r"\d+[.,]?\d*\s?€", r'"(?:price|minPrice|lowestPrice|fromPrice|priceFrom|amount|cents)[A-Za-z]*"\s*:\s*[\d."]+',
            r"EUR", r"application/ld\+json"]
    for p in pats:
        hits = [m for m in re.finditer(p, t)]
        print(f"  {p}: {len(hits)}")
        for m in hits[:6]:
            print("     ", re.sub(r"\s+", " ", t[max(0, m.start() - 120):m.end() + 60]))


rows = cdx("www.ferryhopper.com/en/ferry-routes/direct/")
print("ferryhopper route captures Jun-Nov 2026:", len(rows))
seen = {}
for ts, u in rows:
    seen.setdefault(u.split("?")[0], []).append(ts)
for u in sorted(seen):
    if any(k in u for k in ("piraeus", "rafina", "mykonos", "santorini", "heraklion", "corfu", "zakynthos", "skiathos")):
        print(" ", u, len(seen[u]), sorted({t[:6] for t in seen[u]}))
for u in ["https://www.ferryhopper.com/en/ferry-routes/direct/athens-piraeus-to-santorini",
          "https://www.ferryhopper.com/en/ferry-routes/direct/piraeus-naxos"]:
    if u in seen:
        dump(seen[u][0], u)
        time.sleep(3)
for site in ["www.ferryscanner.com/en/ferry/routes/", "www.ferries-greece.com/", "www.openseas.gr/openseas/en/routes/",
             "www.greekferries.gr/", "www.ferries.gr/en/ferry-routes/", "www.directferries.co.uk/"]:
    rr = cdx(site)
    print(f"\n{site}: {len(rr)} captures Jun-Nov 2026")
    for ts, u in rr[:3]:
        pass
    pick = [x for x in rr if any(k in x[1].lower() for k in ("piraeus", "mykonos", "santorini"))][:1]
    for ts, u in pick:
        dump(ts, u)
    time.sleep(3)
