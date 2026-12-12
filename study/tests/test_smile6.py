from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from better_garch.v06 import price6,Stratified
from better_garch.market import Market,observations,strike_group
from better_garch.learn6 import read_fit,vector
from better_garch.pricing6 import at,combine,smile
from better_garch.curves6 import knots
from better_garch.confirm6 import verify,confirm
from better_garch.trial6 import audit
from better_garch.score6 import score
from better_garch.short_panel import compressed_csv
from better_garch.folds6 import NAMES
from better_garch.path6 import GRID
from better_garch.rate_search import rates,single
import shutil

ROOT=Path(__file__).resolve().parents[1]/'results_v6'

class MatchedSmile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.e=Stratified('cpu')
        m=Market(cls.e,end='2026-01-03',quiet=True)
        cls.c=next(r for r in m.daily['2026-01-02'] if r.series=='202601F2')

    @classmethod
    def tearDownClass(cls):cls.e.close()

    def test_weight_fit(self):
        cfg=read_fit()
        self.assertEqual(cfg['last'],'2025-12-31')
        self.assertEqual([cfg['fit'][k]['quotes'] for k in ('1','2-5')],[2458,7996])
        for h in (1,2,5):
            v=vector(cfg,h);self.assertEqual(len(v),106)
            self.assertTrue(np.all(v>=0));self.assertAlmostEqual(float(v.sum()),1.)
        np.testing.assert_array_equal(vector(cfg,2),vector(cfg,5))

    def test_holdout(self):
        c=self.c;e=self.e;g=knots(c);f=read_fit()
        for o in [c.visible,c.wide,c.parity,c.anchors]:
            self.assertTrue(all(strike_group(int(k))>=0 for k in o.strike))
        self.assertTrue(all(strike_group(int(k))<0 for k in c.targets.strike))
        a=e.black_put(g[1:-1],np.full(len(g)-2,.025))
        basis=np.r_[0.,a,2.]
        p=smile(e,c,g,[basis],f)
        alternate=replace(c,targets=observations([(1234.,100.,200.)]))
        np.testing.assert_array_equal(p,smile(e,alternate,g,[basis],f))
        np.testing.assert_array_equal(knots(alternate),g)

    def test_api_and_convexity(self):
        e=self.e;c=self.c
        k=np.arange(26800,30300,25,dtype=float)
        def px(**kw):return price6(e,c.day,c.series,k,**kw)
        p=px()
        self.assertAlmostEqual(p[k==27550][0],6.885631985160595,places=6)
        np.testing.assert_allclose(p,.75*px(mode='legacy')+.25*px(mode='smoother'),rtol=0,atol=1e-9)
        np.testing.assert_allclose(px(side='call')-p,c.discount*(c.forward-k),atol=1.e-8)
        self.assertGreaterEqual(np.diff(p,2).min(),-1e-7)
        self.assertGreaterEqual(np.diff(p).min(),-1e-7)
        self.assertLessEqual(np.diff(p).max(),25*c.discount+1.e-7)
        with self.assertRaises(ValueError):px(side='bad')

    def test_sealed(self):
        self.assertEqual(verify()['models'],list(NAMES))
        with tempfile.TemporaryDirectory() as t,patch('better_garch.confirm6.window_closed',return_value=False):
            with self.assertRaises(RuntimeError):confirm(t)
            self.assertFalse(list(Path(t).iterdir()))

    def test_matched_persistence(self):
        for rho in GRID:
            z=rates(rho)
            self.assertAlmostEqual(z.fast_persistence*(1-z.slow_weight)+z.slow_persistence*z.slow_weight,rho)
            v=single(rho).physical
            self.assertAlmostEqual(v.beta+v.alpha*v.gamma**2,rho)

    def test_audit(self):
        with tempfile.TemporaryDirectory() as d:
            for s in ('pilot','main'):
                for n in ('run.json','predictions.csv.gz'):shutil.copy(ROOT/s/n,d)
                scores=audit(d,quiet=True)
                self.assertEqual(len(scores),5)
                self.assertEqual(scores[0]['quotes'],9 if s=='pilot' else 3377)
                with (Path(d)/'predictions.csv.gz').open('ab') as f:f.write(b'\x00')
                with self.assertRaises(ValueError):audit(d,quiet=True)

    def test_ablation(self):
        for dataset in ['reserve','rotation']:
            rows=[list(r.values()) for r in compressed_csv(ROOT/'ablation'/dataset/'paired.csv.gz')]
            small=[r for r in rows if r[3]=='1'][:6]
            self.assertTrue(len(small))
            with tempfile.TemporaryDirectory() as d:
                result=score(small,d,True)
                self.assertFalse(result['sufficient_dates'])
                with self.assertRaises(ValueError):score(small+small,d,True)
                small[0][14]=str(float(small[0][14])+.01)
                with self.assertRaises(ValueError):score(small,d,True)

if __name__=='__main__':unittest.main()
