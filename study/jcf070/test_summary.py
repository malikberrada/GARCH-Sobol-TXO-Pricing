"""Tests on old data and synthetic arithmetic. No new pricing sweeps."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import numpy as np

from history import historical, unique
from plan import ROOT, B, TS, slot, audit_seeds, check_release
from summary import bootstrap


class SummaryTests(unittest.TestCase):
    def test_retro_and_pool(self):
        results = historical(ROOT/"results_v7")
        self.assertEqual([round(r["gain_pct"],2) for r in results],
                         [35.23,43.50,45.40,45.38,-15.61,51.15,51.92,51.86])
        for j in (0,4):
            for k in ("rmse_v06","rmse_v07"):
                self.assertAlmostEqual(np.mean([r[k]**2 for r in results[j:j+3]]),results[j+3][k]**2)
            self.assertEqual(results[j+3]["observations"],432)

    def test_pair_resample(self):
        a = np.arange(1.,25.)
        np.testing.assert_allclose(bootstrap(a,a*.25),[50.,50.])
        np.testing.assert_allclose(bootstrap(a,4*a),[-100.,-100.])
        with self.assertRaises(ValueError):
            bootstrap(a,a[:-1])

    def test_seeds(self):
        self.assertEqual(audit_seeds()["fixed_test_scrambles"],24)
        starts=[slot(t,r) for t in TS for r in range(B["rounds"])]
        self.assertTrue(all(np.diff(starts)==B["stride"]))

    def test_duplicate_key(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"bad.csv"
            p.write_text("id,y\n3,4\n3,5\n",encoding="utf8")
            with self.assertRaises(ValueError):
                unique(p,("id",))

    def test_original_manifest(self):
        self.assertEqual(len(check_release()),64)


if __name__=="__main__":
    unittest.main()
