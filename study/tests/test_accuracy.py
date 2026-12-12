import csv
import gzip
from pathlib import Path
import unittest

import numpy as np

from better_garch import Engine
from better_garch.accuracy import closing_slice, price_at_close
from better_garch.market import strike_group
from better_garch.validation import verify_slice


class ClosingAccuracy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Engine("cpu")

    def test_raw_sigma_and_surface_midpoints_on_test_strikes(self):
        path = Path(__file__).resolve().parents[1]/"results_v2"/"predictions.csv.gz"
        with gzip.open(path,"rt") as src:
            row = next(csv.DictReader(src))
        k = int(row["strike"])
        self.assertEqual(strike_group(k),-1)
        for mode in ("prior","local","smile"):
            observed = price_at_close(self.engine,row["date"],row["series"],[k],mode=mode)[0]
            self.assertAlmostEqual(observed,float(row["Better_v2_"+mode]),places=8)
        section = closing_slice(self.engine,row["date"],row["series"])
        np.testing.assert_allclose(section.calls([k])-section.puts([k]),
            float(row["discount"])*(float(row["forward"])-k),atol=1.e-8)

    def test_convex_marginals_and_hidden_quotes(self):
        self.assertEqual(verify_slice(self.engine)["target_perturbation_check"],"passed")


if __name__=="__main__":
    unittest.main()
