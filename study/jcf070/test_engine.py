"""Preflight with the original 0.7 states only. No confirmation prices."""
import unittest
import numpy as np
from better_garch.convergence import scenarios
from better_garch.sobol7 import Stratified
from better_garch.validation7 import K as old_k
from plan import METHODS, PAIR, FULL
from experiment import prices, new_grid, split_grids, trial, FWD


def cross_check(backend):
    a = next(scenarios())[2]
    worst = 0.
    with Stratified(backend) as e:
        for t in [2, 5, 8]:
            g, p = {}, {}
            for method in METHODS:
                g[method] = new_grid(method, t, 4096, 277)
                p[method] = prices(e,[a],t,g[method],old_k)[0]
                e.method = method
                v = FWD*e._price(a,t,old_k,4096,277)
                np.testing.assert_allclose(v,p[method],rtol=0,atol=1e-7)
                worst = max(worst, float(np.max(abs(v-p[method]))))
            x,y,r = [prices(e,[a],t,q,old_k)[0] for q in split_grids(t,4096,g[FULL],g[PAIR])]
            for method,half in [(FULL,y),(PAIR,r)]:
                np.testing.assert_allclose(p[method],(x+half)/2,rtol=0,atol=1e-7)
    return worst


class EngineTests(unittest.TestCase):
    def test_native_and_halves(self):
        self.assertLessEqual(cross_check("cpu"),1e-7)

    def test_deadline(self):
        clock=iter([0,4,10,13]).__next__
        avg,n,used,stop = trial(lambda i: np.array([float(i)]),10,10,50,clock)
        self.assertEqual((avg[0],n,used,stop),(10.5,2,1e-5,1.3e-5))

    def test_no_completed_batch(self):
        with self.assertRaises(RuntimeError):
            trial(lambda i: 1,55,10,30,iter([0,11]).__next__)


if __name__=="__main__":
    unittest.main()
