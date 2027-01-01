from unittest import TestCase
from datetime import datetime, timezone
import numpy as np
from melt import Library, archive, features, STOP, START, DAY, bounds, study
from intervals import forecast, score
from daily import read
from models import ROOT


class RunoffTests(TestCase):
    def test_time_boundaries(self):
        rows = archive("poudre")
        x, q, _ = features(rows)
        self.assertLessEqual(Library(rows).last_target, START + STOP * DAY)
        at = 5300
        a = Library(rows).predict(x[at], q[at])
        b = Library(rows[: STOP + 1]).predict(features(rows[: at + 1])[0][-1], q[at])
        np.testing.assert_array_equal(a, b)
        x[at, 1] = np.nan
        with self.assertRaises(ValueError):
            Library(rows).predict(x[at], q[at])

    def test_bounds_and_revisions(self):
        rows = archive("eagle")
        item = forecast("eagle", rows, datetime(2027, 1, 1, 12, tzinfo=timezone.utc))
        self.assertEqual(item["dates"][0], "2027-01-02")
        for p in item["models"].values():
            for l, v, h in zip(p["lower"], p["flow"], p["upper"]):
                self.assertTrue(0 <= l <= v <= h)
        seen = {}
        self.assertEqual(score([item], rows, seen)["pairs"], 0)
        truth = [["2027-01-02", 100, None, None, None, "Provisional"]]
        first = score([item], truth, seen)
        truth[0][1] = 200
        self.assertEqual(first, score([item], truth, seen))
        self.assertEqual(first["pairs"], 1)

    def test_snow_features(self):
        data = archive("clear")[:100]
        for i, r in enumerate(data):
            r[2] = float(100 - i)
            r[3] = 42.0
        last = features(data)[0][-1]
        np.testing.assert_allclose(last[-3:], [7 / 3, 1.5 * 59 / 60, 1])

    def test_rebuilt_eagle(self):
        import json

        rebuilt = json.loads(json.dumps(study(archive("eagle"))))
        self.assertEqual(rebuilt, read(ROOT / "runoff.json")["eagle"])
