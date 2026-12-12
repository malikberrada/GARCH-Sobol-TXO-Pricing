import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from better_garch import Stratified,price5,shared_price
from better_garch.books import ROOT
from better_garch.experiment import parameters
from better_garch.forward_test import check_lock,confirm
from better_garch.robust import resample,validate
from better_garch.short_panel import compressed_csv
from better_garch.stratified import allocation
from better_garch.validation5 import check5
from better_garch.rate_search import BASE,rates,single
from better_garch.market import Market
from better_garch.pilot import run_pilot
from better_garch.surface_api import load_surface
from better_garch.surface_fit import vintage

RESULTS=Path(__file__).resolve().parents[1]/'results_v5'

class Robust(unittest.TestCase):
    def test_design(self):
        check_lock()
        self.assertEqual(parameters()['train_through'],'2025-12-31')
        model=load_surface()
        self.assertEqual(vintage(model,'2027-06-30'),model['monthly']['2026-12'])
        for by_t in parameters()['fitted'].values():
            for item in by_t.values():self.assertEqual(item['scales'],[1.5,1.5])
        p=single(.975).physical
        self.assertAlmostEqual(p.beta+p.alpha*p.gamma**2,.975)
        x=rates(.975)
        self.assertAlmostEqual((1-x.slow_weight)*x.fast_persistence+x.slow_weight*x.slow_persistence,.975)

    def test_early_exit_without_network(self):
        with patch('better_garch.forward_test.window_closed',return_value=False),patch('better_garch.forward_test.fetch') as get:
            with tempfile.TemporaryDirectory() as out:
                with self.assertRaises(RuntimeError):confirm(out)
                get.assert_not_called()
                self.assertFalse(list(Path(out).iterdir()))

    def test_weight_and_quadrature(self):
        for m in (1,2,3,4):
            a=allocation(m,512)
            self.assertEqual(sum(a),512)
            self.assertTrue(all(x>0 and not x&(x-1) for x in a))
        self.assertLess(check5('cpu')['price_vs_gauss_hermite'],5.e-6)

    def test_paired_blocks(self):
        x=np.arange(51,dtype=float)
        ss=np.column_stack([x+1,4*x+7,x+1])
        out=resample(ss,5,repeats=500,pairs=[('a','b'),('b','a'),('a','a')],ia=[0,1,0],ib=[1,0,2])
        self.assertTrue(out[0]['positive'])
        self.assertLess(out[1]['hi_sim'],0.)
        self.assertAlmostEqual((1-out[0]['gain_pct']/100)*(1-out[1]['gain_pct']/100),1.)
        self.assertFalse(out[2]['positive'])
        with self.assertRaises(ValueError):resample(ss[:6],5)
    def test_labels(self):
        rows=list(compressed_csv(RESULTS/'high'/'predictions.csv.gz'))
        validate(rows)
        with self.assertRaises(ValueError):validate(rows+[rows[0]])
        with self.assertRaises(ValueError):validate([dict(rows[0],asof='2028-01-01')])
        self.assertEqual(len(rows),9921)
    def test_two_step_inequality(self):
        from better_garch.mechanism import certificate2,split
        from better_garch.convergence import scenarios
        for label,t,a in scenarios():
            if t!=2:continue
            upper,diff,residual=certificate2(a,np.array([.94,.95,.99,1.]))
            self.assertGreaterEqual(upper+1.e-14,diff)
            self.assertLess(residual,1.e-12)
            if label=='normal':self.assertLess(upper,1.e-14)
            if label=='stress':self.assertGreater(diff,1.e-9)
        a,b,c=split(np.array([36.,33.,32.,25.]))
        self.assertAlmostEqual(a+b,c)
        self.assertAlmostEqual(c,100./6.)

    def test_heldout_api(self):
        r=next(r for r in compressed_csv(RESULTS/'high'/'predictions.csv.gz') if r['panel']=='regular_replay')
        with Stratified('cpu') as e:
            k=float(r['strike'])
            v=price5(e,r['date'],r['series'],[k])
            self.assertAlmostEqual(v[0],float(r['TwoSpeed_local']),places=5)
            with self.assertRaises(ValueError):Market(e,ROOT,end='2026-01-02',fold=1)
    def test_shared_model(self):
        r=next(compressed_csv(RESULTS/'shared'/'common_average_price.csv.gz'))
        with Stratified('cpu') as e:
            v=shared_price(e,r['date'],r['series'],[float(r['strike'])])
            self.assertAlmostEqual(v[0],float(r['tuned_two']),places=5)
    def test_night_rejection(self):
        with tempfile.TemporaryDirectory() as out:
            v=run_pilot(out,workers=1,quiet=True)
            self.assertEqual(v['targets'],0)
            self.assertEqual(max(v['eligible_pairs'].values()),2)

if __name__=='__main__':unittest.main()
