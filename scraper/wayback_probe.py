"""Διερεύνηση δομής των αρχειοθετημένων σελίδων διαδρομών Ferryhopper."""
import re
import requests
S = requests.Session(); S.headers["User-Agent"] = "ferry-price-observatory/1.0"


def txt(h):
    h = re.sub(r"<(svg|script|style).*?</\1>", "", h, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " | ", h))


for ts, u in [("20260622181737", "https://www.ferryhopper.com/en/ferry-routes/direct/athens-piraeus-to-santorini"),
              ("20260801", "https://www.ferryhopper.com/en/ferry-routes/direct/piraeus-athens-to-mykonos")]:
    t = S.get(f"https://web.archive.org/web/{ts}id_/{u}", timeout=120).text
    print("=====", u)
    for m in re.finditer(r'<table[^>]*class="prices-table__table.*?</table>', t, re.S):
        print("PRICES-TABLE:", txt(m.group(0))[:2500])
    i = t.find('class="operators-widget__container')
    if i > 0:
        print("OPERATORS:", txt(t[i:i + 15000])[:3000])
    i = t.find('class="schedule-widget"')
    if i > 0:
        print("SCHEDULE:", txt(t[i:i + 4000])[:800])
