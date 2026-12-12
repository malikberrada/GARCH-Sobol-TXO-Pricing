"""Observed half-widths on log ratios. These are diagnostics, never stopping rules."""
import argparse
import math
import csv
from pathlib import Path

def run(root):
    out=[]
    for group in ('reserve','rotation'):
        with (root/'ablation'/group/'intervals.csv').open(newline='') as f:
            rows=[r for r in csv.DictReader(f) if r['mode']=='common' and int(r['block'])==5]
        if len(rows)!=5:raise ValueError('Need exactly five primary contrasts')
        for r in rows:
            se=float(r['se_log']);c=float(r['critical'])
            width=100*(-math.expm1(-se*c))
            out.append(dict(panel=group,control=r['control'],gain_pct=r['gain_pct'],
                  threshold_at_observed_se_pct=width,ci_low=r['lo_sim'],ci_high=r['hi_sim'],
                  adjusted_p=r['p_adjusted']))
    with (root/'precision.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=out[0].keys());w.writeheader();w.writerows(out)
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('results',type=Path)
    for r in run(p.parse_args().results):
        print('{panel:10s} {control:12s} detection boundary at fixed SE = {threshold_at_observed_se_pct:.5f}%'.format(**r))
