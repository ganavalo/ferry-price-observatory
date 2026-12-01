"""Διερεύνηση δομής των αρχειοθετημένων σελίδων διαδρομών Ferryhopper."""
import re
import requests
S = requests.Session(); S.headers["User-Agent"] = "ferry-price-observatory/1.0"
for ts, u in [("20260622181737", "https://www.ferryhopper.com/en/ferry-routes/direct/athens-piraeus-to-santorini"),
              ("20260801", "https://www.ferryhopper.com/en/ferry-routes/direct/piraeus-athens-to-mykonos")]:
    t = S.get(f"https://web.archive.org/web/{ts}id_/{u}", timeout=120).text
    i = t.find("schedule-widget")
    block = t[i - 500:i + 9000]
    block = re.sub(r"<(svg|script|style).*?</\1>", "", block, flags=re.S)
    block = re.sub(r'\s(?:style|aria-[a-z]+|data-v-[0-9a-f]+|loading|width|height|alt|src|srcset)="[^"]*"', "", block)
    block = re.sub(r"\s+", " ", block)
    print("=====", u, len(t))
    for k in range(0, len(block), 300):
        print(block[k:k + 300])
    # other price-bearing classes
    print("classes with price:", sorted(set(re.findall(r'class="([^"]*(?:price|fare|amount)[^"]*)"', t)))[:40])
    print("json-ld:", [m[:300] for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', t, re.S)][:3])
