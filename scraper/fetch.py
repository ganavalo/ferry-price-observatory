"""Ημερήσια συλλογή τιμών για τις 40 συνδέσεις. Εκτέλεση: python -m scraper.fetch"""
import csv
import datetime as dt
import json
import os
import sys
import time
import unicodedata
from pathlib import Path

from .mcp_client import FerryhopperMCP, MCPError
from .routes import PORTS, ROUTES, classify

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OBS_DIR = DATA / "observations"
PORTS_CACHE = DATA / "ports_resolved.json"
HORIZONS = [int(h) for h in os.environ.get("HORIZONS", "7,30").split(",")]
DELAY = float(os.environ.get("REQUEST_DELAY", "2"))

FIELDS = ["collected_on", "route_id", "route", "from_port", "to_port", "departure_date", "horizon_days",
          "departure_time", "arrival_time", "company", "vessel", "category", "min_price_eur", "accommodations"]


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return "".join(ch for ch in s.lower() if ch.isalnum())


def resolve_ports(client: FerryhopperMCP) -> dict:
    """Αντιστοιχίζει τα ελληνικά ονόματα λιμένων σε ονόματα της Ferryhopper και τα αποθηκεύει."""
    cache = json.loads(PORTS_CACHE.read_text()) if PORTS_CACHE.exists() else {}
    missing = [k for k in PORTS if k not in cache]
    ports_tmp = {}
    if not missing:
        return cache
    try:
        fh_ports = [p for p in client.get_ports() if (p.get("countryName") or "").lower() in ("greece", "ελλάδα", "")]
    except Exception as e:
        print(f"get_ports απέτυχε ({e}); χρήση των πρώτων υποψήφιων ονομάτων", file=sys.stderr)
        fh_ports = []
    if fh_ports:
        (DATA / "ferryhopper_ports.json").write_text(json.dumps(fh_ports, ensure_ascii=False, indent=0))
    by_norm = {norm(p["name"]): p["name"] for p in fh_ports}
    for gr in missing:
        found = None
        for cand in PORTS[gr]:
            if norm(cand) in by_norm:
                found = by_norm[norm(cand)]
                break
        if not found:
            for cand in PORTS[gr]:
                hits = [name for n, name in by_norm.items() if norm(cand) in n]
                if hits:
                    found = sorted(hits, key=len)[0]
                    break
        if found:
            cache[gr] = found
        else:  # δεν αποθηκεύεται, ώστε να ξαναδοκιμαστεί την επόμενη φορά
            ports_tmp[gr] = PORTS[gr][0]
            print(f"ΠΡΟΣΟΧΗ: δεν βρέθηκε λιμάνι για {gr}, δοκιμή με '{ports_tmp[gr]}'", file=sys.stderr)
    PORTS_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1, sort_keys=True))
    return {**cache, **ports_tmp}


def extract_rows(result: dict, route_id: int, route: str, frm: str, to: str, date: str, horizon: int, today: str):
    rows = []
    for leg in result.get("legs", []):
        for opt in leg.get("options", []):
            segs = opt.get("segments", [])
            if len(segs) != 1:  # μόνο απευθείας δρομολόγια
                continue
            seg = segs[0]
            accs = [(a.get("type"), (a.get("expectedPrice") or {}).get("totalPriceInCents"))
                    for a in seg.get("accommodations", [])]
            prices = [c for _, c in accs if isinstance(c, (int, float)) and c > 0]
            if not prices:
                continue
            # «Οικονομική θέση»: τιμή καταστρώματος αν υπάρχει, αλλιώς η φθηνότερη θέση
            deck = [c for t, c in accs if (t or "").startswith("LOUNGE_DECK") and isinstance(c, (int, float)) and c > 0]
            economy = min(deck) if deck else min(prices)
            comp = seg.get("ownerCompany") or seg.get("marketingCompany") or ""
            if isinstance(comp, dict):
                comp = comp.get("name", "")
            vessel = (seg.get("vessel") or {}).get("name", "")
            rows.append({
                "collected_on": today, "route_id": route_id, "route": route, "from_port": frm, "to_port": to,
                "departure_date": date, "horizon_days": horizon,
                "departure_time": seg.get("departureDateTime", ""), "arrival_time": seg.get("arrivalDateTime", ""),
                "company": comp,
                "vessel": vessel, "category": classify(vessel, [t for t, _ in accs]),
                "min_price_eur": round(economy / 100, 2),
                "accommodations": "|".join(f"{t}:{c}" for t, c in accs),
            })
    return rows


def main():
    today = dt.date.today()
    client = FerryhopperMCP()
    ports = resolve_ports(client)
    out = OBS_DIR / f"{today:%Y-%m}.csv"
    OBS_DIR.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        with out.open() as f:
            done = {(r["route_id"], r["horizon_days"]) for r in csv.DictReader(f) if r["collected_on"] == today.isoformat()}
    new_file = not out.exists()
    errors = 0
    with out.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            w.writeheader()
        for rid, name, a, b in ROUTES:
            for h in HORIZONS:
                if (str(rid), str(h)) in done:
                    continue
                date = (today + dt.timedelta(days=h)).isoformat()
                try:
                    res = client.search(ports[a], ports[b], date)
                    rows = extract_rows(res, rid, name, ports[a], ports[b], date, h, today.isoformat())
                    w.writerows(rows)
                    print(f"{rid:02d} {name} +{h}: {len(rows)} δρομολόγια")
                except Exception as e:  # συνεχίζουμε με τις υπόλοιπες συνδέσεις
                    errors += 1
                    print(f"{rid:02d} {name} +{h}: ΣΦΑΛΜΑ {e}", file=sys.stderr)
                time.sleep(DELAY)
    total = len(ROUTES) * len(HORIZONS)
    print(f"Ολοκληρώθηκε: {total - errors}/{total} αναζητήσεις χωρίς σφάλμα")
    if errors == total:
        sys.exit(1)


if __name__ == "__main__":
    main()
