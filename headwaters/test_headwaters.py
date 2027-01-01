import unittest

import numpy as np
from daily import reconcile, forecast, read
from feeds import add, join, DAY, START
from freeze import load
from models import ROOT, reference, predict, samples, WINDOW, H, GAP, NAMES


class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = reference()
        cls.x, cls.y = samples(cls.rows)

    def test_clock(self):
        for i in [0, 100, len(self.y)-1]:
            start = i + WINDOW + GAP
            self.assertEqual(self.y[i].tolist(), [r[1] for r in self.rows[start:start+H]])
            self.assertAlmostEqual(np.expm1(self.x[i,-1,0]*1.5+4.5), self.rows[start-GAP-1][1], places=3)

    def test_no_lookahead(self):
        rows = [r[:] for r in self.rows[:100]]
        rows[WINDOW][1] *= 10
        xx, _ = samples(rows)
        np.testing.assert_array_equal(self.x[0], xx[0])

    def test_feed_rejections(self):
        with self.assertRaises(ValueError):
            add({"2010-01-01": 1}, "2010-01-01", 1, 0, 10)
        for bad in [-1, float("inf"), float("nan")]:
            with self.assertRaises(ValueError):
                add({}, "2010-01-01", bad, 0, 10)
        with self.assertRaises(ValueError):
            join({"links":[{"rel":"next"}]}, [], START)
        with self.assertRaises(ValueError):
            join({"links":[], "features":[]}, [{"stationTriplet":"wrong"}], START)
        with self.assertRaises(ValueError):
            forecast(self.rows, START + DAY * (len(self.rows)+4), {})

    def test_archived_parameters(self):
        a = (START.replace(year=2024)-START).days - WINDOW - GAP
        b = (START.replace(year=2026)-START).days - WINDOW - GAP - H + 1
        model, widths = load()
        forecasts = predict(model, self.x[a:b])
        self.assertEqual(forecasts.shape, (3,725,7))
        self.assertTrue((widths > 0).all())
        report = read(ROOT / "benchmark.json")
        for name, pred in zip(NAMES, forecasts):
            self.assertAlmostEqual(abs(pred-self.y[a:b]).mean(), report["models"][name]["mae"], delta=.01)

    def test_first_seen_is_stable(self):
        issue = dict(version="a", dates=["2027-01-02","2027-01-03"], predictions={"Ridge":[8,3]},
                     bounds={"Ridge":[[5,1],[11,4]]})
        first = {}
        self.assertEqual(reconcile([issue], {}, first), ([],0))
        new, n = reconcile([issue], {"2027-01-02": (10,"Provisional")}, first)
        self.assertEqual(new[0]["mae"], 2)
        self.assertEqual(new[0]["coverage"], 1)
        later, n = reconcile([issue], {"2027-01-02": (15,"Approved")}, first)
        self.assertEqual(n, 1)
        self.assertEqual(new, later)
