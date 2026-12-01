"""Υπολογίζει ημερήσιους & μηνιαίους μέσους όρους ανά σύνδεση/κατηγορία και γράφει τα JSON του dashboard.
Εκτέλεση: python -m scraper.aggregate"""
import csv
import datetime as dt
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

from .routes import ROUTES

ROOT = Path(__file__).resolve().parent.parent
OBS_DIR = ROOT / "data" / "observations"
MIN_DIR = ROOT / "data" / "ministry"
OUT = ROOT / "docs" / "data"


def load_obs():
    for p in sorted(OBS_DIR.glob("*.csv")):
        with p.open() as f:
            yield from csv.DictReader(f)


def stats(vals):
    return {"n": len(vals), "avg": round(mean(vals), 2), "median": round(median(vals), 2),
            "min": round(min(vals), 2), "max": round(max(vals), 2)}


def main():
    daily = defaultdict(list)    # (route, cat, collected_on, horizon) -> prices
    monthly = defaultdict(list)  # (route, cat, month) -> prices
    monthly_h = defaultdict(list)
    for r in load_obs():
        try:
            price = float(r["min_price_eur"])
        except (TypeError, ValueError):
            continue
        rid, cat, day, h = int(r["route_id"]), r["category"], r["collected_on"], int(r["horizon_days"])
        daily[(rid, cat, day, h)].append(price)
        monthly[(rid, cat, day[:7])].append(price)
        monthly_h[(rid, cat, day[:7], h)].append(price)

    daily_out = [{"route_id": k[0], "category": k[1], "date": k[2], "horizon": k[3], **stats(v)}
                 for k, v in sorted(daily.items())]
    monthly_out = []
    for (rid, cat, month), v in sorted(monthly.items()):
        row = {"route_id": rid, "category": cat, "month": month, **stats(v)}
        for (r2, c2, m2, h), vh in monthly_h.items():
            if (r2, c2, m2) == (rid, cat, month):
                row[f"avg_h{h}"] = round(mean(vh), 2)
        monthly_out.append(row)
    # Μεταβολή % σε σχέση με τον ίδιο μήνα του προηγούμενου έτους
    idx = {(m["route_id"], m["category"], m["month"]): m for m in monthly_out}
    for m in monthly_out:
        prev = idx.get((m["route_id"], m["category"], f"{int(m['month'][:4]) - 1}{m['month'][4:]}"))
        m["yoy_pct"] = round((m["avg"] / prev["avg"] - 1) * 100, 2) if prev else None

    ministry = []
    for p in sorted(MIN_DIR.glob("*.csv")):
        with p.open() as f:
            ministry += list(csv.DictReader(f))
    # Μηνιαίος μέσος όρος των εβδομαδιαίων τιμών του υπουργείου (μήνας = μήνας έναρξης εβδομάδας)
    mm = defaultdict(list)
    for r in ministry:
        if r["economy_eur"] and r["route_id"]:
            mm[(int(r["route_id"]), r["category"], r["week_start"][:7])].append(float(r["economy_eur"]))
    ministry_monthly = [{"route_id": k[0], "category": k[1], "month": k[2], "weeks": len(v), "avg": round(mean(v), 2)}
                        for k, v in sorted(mm.items())]
    mmi = {(m["route_id"], m["category"], m["month"]): m for m in ministry_monthly}
    for m in monthly_out:
        prev_key = (m["route_id"], m["category"], f"{int(m['month'][:4]) - 1}{m['month'][4:]}")
        if m["yoy_pct"] is None and prev_key in mmi:  # σύγκριση με τα στοιχεία του υπουργείου
            m["yoy_pct"] = round((m["avg"] / mmi[prev_key]["avg"] - 1) * 100, 2)
            m["yoy_source"] = "ΥΝΑΝΠ"

    # Τιμές «από» αρχειοθετημένων σελίδων Ferryhopper (Wayback Machine)
    wb = defaultdict(list)
    wbp = ROOT / "data" / "wayback" / "ferryhopper_route_pages.csv"
    if wbp.exists():
        with wbp.open() as f:
            for r in csv.DictReader(f):
                cv = r["cv_from"] or r["adult_from_ab"]
                if cv:
                    wb[(int(r["route_id"]), "CV", r["month"])].append(float(cv))
                if r["hs_from"]:
                    wb[(int(r["route_id"]), "HS", r["month"])].append(float(r["hs_from"]))
    wayback_monthly = [{"route_id": k[0], "category": k[1], "month": k[2], "snapshots": len(v), "from": round(mean(v), 2)}
                       for k, v in sorted(wb.items())]

    OUT.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"),
        "routes": [{"id": i, "name": n} for i, n, _, _ in ROUTES],
        "monthly": monthly_out, "ministry_monthly": ministry_monthly, "wayback_monthly": wayback_monthly,
    }
    (OUT / "summary.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    # Ημερήσια σειρά ανά σύνδεση σε ξεχωριστό αρχείο, ώστε η σελίδα να φορτώνει μόνο ό,τι χρειάζεται
    (OUT / "daily").mkdir(exist_ok=True)
    per_route = defaultdict(list)
    for d in daily_out:
        per_route[d["route_id"]].append([d["category"], d["date"], d["horizon"], d["avg"], d["n"]])
    for rid, *_ in ROUTES:
        (OUT / "daily" / f"{rid:02d}.json").write_text(json.dumps(per_route.get(rid, []), separators=(",", ":")))

    names = {i: n for i, n, _, _ in ROUTES}
    with (ROOT / "data" / "monthly_summary.csv").open("w", newline="") as f:
        cols = ["month", "route_id", "route", "category", "n", "avg", "median", "min", "max", "avg_h7", "avg_h30", "yoy_pct"]
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for m in monthly_out:
            w.writerow({**m, "route": names.get(m["route_id"], "")})
    print(f"{len(monthly_out)} μηνιαίες γραμμές, {len(daily_out)} ημερήσιες")


if __name__ == "__main__":
    main()
