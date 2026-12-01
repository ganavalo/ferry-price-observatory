"""Δείκτης τιμών καταναλωτή (Eurostat HICP) για «Επιβατικές μεταφορές μέσω θάλασσας», Ελλάδα, μηνιαίος.
Χρησιμοποιείται ως ενδεικτικό μέτρο για την περίοδο που δεν υπάρχουν τιμές ανά σύνδεση (Ιούν 2025 και μετά).
Εκτέλεση: python -m scraper.hicp"""
import csv
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "hicp_sea_passenger_gr.csv"
API = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
COICOPS = ["CP0734", "CP07340", "CP073", "CP0734_0735"]
S = requests.Session()
S.headers["User-Agent"] = "ferry-price-observatory/1.0"


def series(dataset: str, coicop: str, unit: str) -> dict:
    r = S.get(API + dataset, params={"geo": "EL", "coicop": coicop, "unit": unit, "format": "JSON",
                                     "lang": "EN", "sinceTimePeriod": "2015-01"}, timeout=90)
    if r.status_code != 200:
        return {}
    j = r.json()
    idx = j["dimension"]["time"]["category"]["index"]
    pos = {v: k for k, v in idx.items()}
    label = j["dimension"]["coicop"]["category"]["label"].get(coicop, coicop)
    return {"label": label, "data": {pos[int(i)]: v for i, v in j.get("value", {}).items()}}


def list_coicops():
    r = S.get(API + "prc_hicp_manr", params={"geo": "EL", "format": "JSON", "lang": "EN", "lastTimePeriod": 1}, timeout=90)
    labels = r.json()["dimension"]["coicop"]["category"]["label"]
    for k, v in labels.items():
        if any(w in v.lower() for w in ("sea", "water", "passenger transport")):
            print("  διαθέσιμο:", k, v)


def main():
    for coicop in COICOPS:
        rate = series("prc_hicp_manr", coicop, "RCH_A")
        if not rate.get("data"):
            continue
        index = {}
        for unit in ("I25", "I15"):
            index = series("prc_hicp_midx", coicop, unit)
            if index.get("data"):
                index["unit"] = unit
                break
        months = sorted(set(rate["data"]) | set(index.get("data", {})))
        with OUT.open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["month", "coicop", "label", "index", "index_base", "yoy_pct"])
            for m in months:
                w.writerow([m.replace("M", "-"), coicop, rate["label"], index.get("data", {}).get(m, ""),
                            index.get("unit", ""), rate["data"].get(m, "")])
        print(f"{coicop} ({rate['label']}): {len(months)} μήνες, τελευταίος {months[-1]}")
        return
    print("Δεν βρέθηκε σειρά HICP για θαλάσσιες μεταφορές", file=sys.stderr)
    list_coicops()
    sys.exit(1)


if __name__ == "__main__":
    main()
