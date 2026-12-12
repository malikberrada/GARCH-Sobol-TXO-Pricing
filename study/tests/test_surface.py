import csv
import gzip
import unittest
from copy import deepcopy
from pathlib import Path

import numpy as np

from better_garch import Engine
from better_garch.surface_api import closing_slice, price_at_close
from better_garch.market import make_chain, strike_group
from better_garch.books import ROOT
from better_garch.validation3 import checks


class MatchedSurfaces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Engine("cpu")
        report = Path(__file__).resolve().parents[1] / "results_v3" / "high" / "new_regular.csv.gz"
        with gzip.open(report, "rt") as stream:
            cls.row = next(csv.DictReader(stream))

    @classmethod
    def tearDownClass(cls):
        cls.engine.close()

    def test_public_december_prices_and_parity(self):
        r = self.row
        strike = int(r["strike"])
        for model in ("HN", "HT", "Better"):
            for mode in ("prior", "local", "smile-v02"):
                field = "smile_v02" if mode == "smile-v02" else mode
                premium = price_at_close(self.engine, r["date"], r["series"], [strike], mode=mode, model=model)
                self.assertAlmostEqual(premium[0], float(r[f"{model}_{field}"]), places=8)
            for shared, suffix in ((False, "smile"), (True, "common")):
                sl = closing_slice(self.engine, r["date"], r["series"], model=model, common=shared)
                put = sl.puts([strike])[0]
                self.assertAlmostEqual(put, float(r[f"{model}_{suffix}"]), places=8)
                self.assertAlmostEqual(sl.calls([strike])[0] - put,
                                       float(r["discount"]) * (float(r["forward"]) - strike), places=8)

    def test_permanent_put_and_call_are_hidden_before_parity(self):
        r = self.row
        with gzip.open(ROOT / "december_books.csv.gz", "rt") as stream:
            rows = [line for line in csv.DictReader(stream)
                    if line["date"] == r["date"] and line["series"] == r["series"]]
        with gzip.open(ROOT / "december_spot.csv.gz", "rt") as stream:
            spot = next(float(line["close"]) for line in csv.DictReader(stream) if line["date"] == r["date"])
        changed = deepcopy(rows)
        for quote in changed:
            if strike_group(int(quote["strike"])) == -1:
                quote.update(put_bid="500", put_ask="510", call_bid="9000", call_ask="9010")
        original, stressed = [make_chain(self.engine, r["date"], r["series"], panel, spot, None)
                              for panel in (rows, changed)]
        self.assertEqual(original.forward, stressed.forward)
        for name in ("visible", "anchors", "wide", "parity"):
            a, b = getattr(original, name), getattr(stressed, name)
            for field in ("strike", "bid", "ask"):
                np.testing.assert_array_equal(getattr(a, field), getattr(b, field))

    def test_shape_and_date_restrictions(self):
        self.assertEqual(checks(self.engine)["monthly_cutoffs_verified"], 12)
        with self.assertRaisesRegex(ValueError, "first fitted monthly smile"):
            closing_slice(self.engine, "2025-05-01", "202505")
