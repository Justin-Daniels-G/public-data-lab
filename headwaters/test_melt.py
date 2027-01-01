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

        rebuilt = json.loads(json.dumps(study(archive("eagle"), legacy=True)))
        self.assertEqual(rebuilt, read(ROOT / "runoff.json")["eagle"])

    def test_roaring_fork_and_blend(self):
        rows = archive("roaring")
        self.assertEqual(len(rows), 6208)
        self.assertTrue(all(row[1] is not None for row in rows))
        item = forecast("roaring", rows, datetime(2027, 1, 1, 12, tzinfo=timezone.utc))
        models = item["models"]
        np.testing.assert_allclose(
            models["Blend"]["flow"],
            (np.array(models["Standard"]["flow"]) + models["Boosted trees"]["flow"])
            / 2,
            atol=0.0011,
        )
        for curve in models.values():
            self.assertTrue(
                all(
                    0 <= l <= v <= u
                    for l, v, u in zip(curve["lower"], curve["flow"], curve["upper"])
                )
            )

    def test_adaptation_rejects_unsettled_windows(self):
        from melt import adaptive

        origins = np.arange(220)
        errors = np.ones((220, 4, 5))
        errors[94:] = 1000
        fixed = np.full((4, 5), 0.5)
        adjusted = adaptive(fixed, errors, origins, 100)
        np.testing.assert_array_equal(adjusted[:2], fixed[:2])
        np.testing.assert_array_equal(adjusted[2:], np.ones((2, 5)))
        with self.assertRaises(ValueError):
            adaptive(fixed, errors, origins, 30)

    def test_boosted_forecast_honors_training_cutoff(self):
        rows = archive("roaring")
        x, q, _ = features(rows)
        a = Library(rows).forecast_batch(x[-3:], q[-3:])
        b = Library(rows[: STOP + 1]).forecast_batch(x[-3:], q[-3:])
        np.testing.assert_allclose(a, b)
