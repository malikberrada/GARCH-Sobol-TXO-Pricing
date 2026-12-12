"""Checks specific to the full-net integration and its controls."""
from pathlib import Path
import tempfile
import unittest

import numpy as np
from scipy.stats import qmc
from scipy.special import ndtri

from better_garch.audit7 import checked, record
from better_garch.convergence import scenarios
from better_garch.engine import array
from better_garch.sobol7 import full_grid, PairedSobol, Stratified
from better_garch.stratified import allocation
from better_garch.v07 import price7, verify
from better_garch.validation7 import validate


class FullNet(unittest.TestCase):
    def test_sealed_inputs(self):
        cfg = verify()
        self.assertEqual(cfg["version"], "0.7.0")
        self.assertEqual(cfg["seeds"], [7841, 1069, 15217, 45053])

    def test_draws_are_full_nets(self):
        n, d, seed = 1024, 4, 319
        grid = full_grid(d+1, n, seed).reshape(n, d, 3)
        sizes = allocation(d, n)
        start = 0
        for j, child in enumerate(np.random.SeedSequence(seed).generate_state(len(sizes))):
            count = sizes[j]
            block = grid[start:start+count]
            u = qmc.Sobol(2*d, scramble=True, seed=int(child)).random_base2(count.bit_length()-1)
            np.testing.assert_array_equal(block[:,:,:2], ndtri(np.clip(u, 1e-15, 1-1e-15)).reshape(count,d,2))
            for t in range(d):
                self.assertTrue(np.all((block[:,t,2]<0)==bool(j & (1<<t))))
            np.testing.assert_allclose(abs(block[:,:,2]).prod(axis=1), n/count, atol=1e-12)
            start += count
        self.assertEqual(start,n)
        self.assertFalse(grid.flags.writeable)

    def test_remaining_uniforms_and_caching(self):
        a = full_grid(10, 256, 20)
        self.assertIs(a, full_grid(10, 256, 20))
        self.assertFalse(np.array_equal(a, full_grid(10, 256, 21)))
        u = a[:, 2::3]
        self.assertTrue((np.abs(u[:,:4])>1).all())
        self.assertTrue(((u[:,4:]>=0)&(u[:,4:]<1)).all())
        for steps, n in ((1,256), (2,10), (5,18)):
            with self.assertRaises(ValueError):
                full_grid(steps,n,1)

    def test_legacy_branch_and_limits(self):
        k = array([.95,.99,1.])
        with PairedSobol("cpu") as old, Stratified("cpu") as new, Stratified("cpu",method="stratified_anti") as paired:
            for _, t, a in scenarios():
                np.testing.assert_array_equal(old._price(a,t,k,512,291), paired._price(a,t,k,512,291))
                for h,n in ((1,256), (t,8)):
                    np.testing.assert_array_equal(old._price(a,h,k,n,1), new._price(a,h,k,n,1))
                b = a.copy()
                b[13] = 0
                np.testing.assert_array_equal(old._price(b,t,k,256,291), new._price(b,t,k,256,291))
                self.assertGreater(np.max(abs(old._price(a,t,k,512,291)-new._price(a,t,k,512,291))), 1.e-12)
            with self.assertRaises(TypeError):
                price7(old,"2026-01-02","202601F2",k)
            with self.assertRaises(TypeError):
                price7(paired,"2026-01-02","202601F2",k)
        with self.assertRaises(ValueError):
            Stratified("cpu",method="unknown")

    def test_mass_and_quadrature(self):
        x = validate()
        self.assertIsNone(x["gpu_vs_cpu"])
        self.assertLess(x["max_quad_error_per_forward"],5.e-6)
        self.assertLess(x["stratum_mass_error"],1.e-12)

    def test_reference_price_and_shape(self):
        k = np.arange(27000, 30225, 25, dtype=float)
        with Stratified("cpu") as e:
            def px(**kw):
                return price7(e,"2026-01-02","202601F2",k,**kw)
            y = px()
            self.assertAlmostEqual(float(y[k==27550][0]), 6.882460103619263, places=6)
            np.testing.assert_allclose(y, .75*px(mode="legacy")+.25*px(mode="smoother"), atol=1e-9,rtol=0.)
            np.testing.assert_allclose(px(side="call")-y,.999808237567*(29407.45348869-k),atol=1e-8,rtol=0.)
            self.assertGreaterEqual(np.diff(y,2).min(),-1e-7)
            self.assertGreaterEqual(np.diff(y).min(),-1e-7)
            self.assertLessEqual(np.diff(y).max(),25*.999808237567+1e-7)

    def test_invalid_run(self):
        with tempfile.TemporaryDirectory() as t:
            out = Path(t)
            (out/"prices.csv.gz").write_bytes(b'placeholder')
            record(out,"cpu","main")
            with self.assertRaises(ValueError):
                checked(out,"pilot")
            (out/"prices.csv.gz").write_bytes(b'corrupted')
            with self.assertRaises(ValueError):
                checked(out,"main")


if __name__ == "__main__":
    unittest.main()
