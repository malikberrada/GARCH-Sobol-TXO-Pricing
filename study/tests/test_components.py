import csv
import gzip
from pathlib import Path
import unittest
from copy import deepcopy

import numpy as np

from better_garch import Engine, VarianceComponents, closing_slice, price_at_close
from better_garch.accuracy import frozen
from better_garch.component_api import load_components, mark_all, state_stream
from better_garch.components import parent_dynamics
from better_garch.market import Market, Observations, strike_group
from better_garch.surface_api import PRECISION, load_surface
from better_garch.validation4 import component_checks

REPORT = Path(__file__).resolve().parents[1]/"results_v4"/"high"


def first_row(cohort):
    with gzip.open(REPORT/(cohort+".csv.gz"),"rt") as file:
        return next(csv.DictReader(file))


class TwoSpeedPricing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Engine("cpu")

    @classmethod
    def tearDownClass(cls):
        cls.engine.close()

    def test_structural_mechanisms_and_nesting(self):
        result = component_checks(self.engine)
        self.assertGreater(result["physical_half_lives"][1],result["physical_half_lives"][0])
        self.assertLess(result["nested_one_rate_max_abs_error"],1e-12)
        for rates in ((.95,.95,.3),(.90,1.,.3),(.90,.99,0.),(.20,.99,.3)):
            with self.assertRaises(ValueError):
                VarianceComponents(*rates).rates(parent_dynamics().physical)

    def test_all_public_prices_match_archive(self):
        row = first_row("december_replay")
        k = int(row["strike"])
        self.assertEqual(strike_group(k),-1)
        for mode in ("prior","local","smile","raw-prior","raw-local"):
            price = price_at_close(self.engine,row["date"],row["series"],[k],mode=mode)
            self.assertAlmostEqual(price[0],float(row["TwoSpeed_"+mode.replace("-","_")]),places=7)
        section = closing_slice(self.engine,row["date"],row["series"],common=True)
        self.assertAlmostEqual(section.puts([k])[0],float(row["TwoSpeed_common"]),places=7)
        k_grid = np.arange(34250.,48000.,50.)
        puts = section.puts(k_grid)
        slopes = np.diff(puts)/50.
        self.assertGreaterEqual(np.diff(slopes).min(),-1.e-9)
        np.testing.assert_allclose(section.calls(k_grid)-puts,
            float(row["discount"])*(float(row["forward"])-k_grid),atol=1.e-8)

    def test_longer_series_and_deep_strikes(self):
        for label in ("regular_6_10","deep_regular"):
            row = first_row(label)
            price = price_at_close(self.engine,row["date"],row["series"],[int(row["strike"])])
            self.assertAlmostEqual(price[0],float(row["TwoSpeed_smile"]),places=7)

    def test_masked_prices_and_strikes_do_not_enter_calibration(self):
        end = "2026-01-10"
        market = Market(self.engine,end=end,quiet=True)
        cfg = load_components()
        parent, surface = frozen(),load_surface()
        spec = VarianceComponents(**cfg["chosen"])
        num = PRECISION["reference"]
        hist = {n:dict(state_stream(self.engine,market,n,spec,num,parent,end)) for n in ("OneSpeed","TwoSpeed")}
        for single in (True,False):
            c = next(c for d in market.days if d>="2026" for c in market.daily[d]
                     if len(c.targets) and (c.steps==1)==single)
            state = {n:h[c.day] for n,h in hist.items()}
            modified = deepcopy(c)
            obs = c.targets
            modified.targets = Observations(obs.strike+17,obs.bid+400,obs.ask+415)
            def prices(book):
                return mark_all(self.engine,book,state,"TwoSpeed",num,parent,surface,cfg,obs.strike)
            np.testing.assert_array_equal(prices(c),prices(modified))


if __name__=="__main__":
    unittest.main()
