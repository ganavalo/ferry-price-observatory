import unittest

from scraper.fetch import extract_rows
from scraper.routes import classify


class T(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(classify("WorldChampion Jet"), "HS")
        self.assertEqual(classify("Flyingcat 6"), "HS")
        self.assertEqual(classify("Blue Star Delos"), "CV")

    def test_extract(self):
        res = {"legs": [{"options": [
            {"id": "a", "segments": [{"departureDateTime": "2026-12-07T07:00:00+02:00", "ownerCompany": "Blue Star",
                                      "vessel": {"name": "Blue Star Delos"},
                                      "accommodations": [{"type": "LOUNGE_DECK", "expectedPrice": {"totalPriceInCents": 4150}},
                                                         {"type": "SEAT_NUMBERED_STANDARD", "expectedPrice": {"totalPriceInCents": 5200}}]}]},
            {"id": "b", "segments": [{}, {}]},
        ]}]}
        rows = extract_rows(res, 24, "Π-Μ", "Piraeus", "Mykonos", "2026-12-07", 7, "2026-11-30")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["min_price_eur"], 41.5)
        self.assertEqual(rows[0]["category"], "CV")


if __name__ == "__main__":
    unittest.main()
