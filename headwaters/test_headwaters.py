import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from daily import publish, reconcile, forecast, read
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
        # Regional refreshes can receive a gap in a previously observed series.
        for current in ({}, {"2027-01-02": (None, "missing")}):
            replayed, count = reconcile([issue], current, first)
            self.assertEqual(replayed, new)
            self.assertEqual(count, 0)
        self.assertNotIn("2027-01-03", first)

    def test_daily_replay(self):
        # Use four real historical cutoffs. Stub only the expensive refit, network and clock.
        def subset(end):
            return self.rows[:(end - START).days + 1]

        with TemporaryDirectory() as tmp, patch("daily.fit", return_value=load()[0]), \
                patch("daily.download", side_effect=subset) as feed, patch("daily.datetime") as clock:
            folder = Path(tmp)
            record = folder / "issues/2026-12-01.json"
            for day in range(1, 5):
                clock.now.return_value = datetime(2026, 12, day, 16, tzinfo=timezone.utc)
                publish(folder)
                if day == 1:
                    original = record.read_bytes()
                    publish(folder)
                    self.assertEqual(feed.call_count, 1)
                view = read(folder / "latest.json")
                self.assertEqual(view["runs"], day)
                self.assertEqual(view["settled"], int(day == 4))
            self.assertEqual(record.read_bytes(), original)
            self.assertEqual(len(view["scores"]), 4)
            self.assertTrue(all(s["n"] == 1 for s in view["scores"]))
            clock.now.return_value = datetime(2026, 12, 5, 16, tzinfo=timezone.utc)
            feed.side_effect = ValueError("stale source")
            with self.assertRaises(ValueError):
                publish(folder)
            self.assertEqual(read(folder / "latest.json"), view)
            self.assertFalse((folder / "issues/2026-12-05.json").exists())
