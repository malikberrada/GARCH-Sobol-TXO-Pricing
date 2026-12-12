import csv
import gzip
import unittest
from pathlib import Path

import numpy as np

from better_garch import Engine, state_at_close
from better_garch.checks import verify
from better_garch.study import Panel


class CalibrationIsolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine=Engine("cpu")
        cls.panel=Panel(cls.engine,quiet=True)

    def test_future_and_reserved_quotes(self):
        day="2025-04-15"
        b=next(b for b in self.panel.daily[day] if b.steps==1)
        def prices():
            state=state_at_close(self.engine,day,panel=self.panel)
            return state.price(self.engine,b.forward,b.strike,b.steps,discount=b.discount)
        expected=prices()
        changed=[]
        try:
            for d in self.panel.days:
                for book in self.panel.daily[d]:
                    idx=np.arange(len(book.k)) if d>=day else book.test
                    changed.append((book,idx,book.log_iv[idx].copy()))
                    book.log_iv[idx]+=.5
            np.testing.assert_array_equal(prices(),expected)
        finally:
            for book,idx,values in changed:
                book.log_iv[idx]=values

    def test_state_matches_a_saved_prediction(self):
        results=Path(__file__).resolve().parents[1]/"results"/"predictions.csv.gz"
        with gzip.open(results,"rt") as fp:
            row=next(r for r in csv.DictReader(fp) if r["steps"]=="3")
        state=state_at_close(self.engine,row["date"],panel=self.panel)
        b=next(b for b in self.panel.daily[row["date"]] if b.series==row["series"])
        value=state.price(self.engine,b.forward,[int(row["strike"])],b.steps,b.discount)[0]
        self.assertAlmostEqual(value,float(row["Better"]),places=8)

    def test_independent_pricers(self):
        verify(self.engine,verbose=False)


if __name__=="__main__":
    unittest.main()
