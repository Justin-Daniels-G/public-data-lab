from unittest import TestCase
import numpy as np
import torch
from melt import STOP, DAYS
from weather_head import training_ids, inputs, WeatherHead
from weather_daily import scores


class WeatherTests(TestCase):
    def test_no_late_labels(self):
        last = STOP - DAYS - 2
        a = np.ones((STOP, DAYS))
        a[last - 1, 0] = np.nan
        np.testing.assert_array_equal(training_ids(np.arange(last-1, last+2), a, a), [last])

    def test_mask_preserves_base(self):
        h = torch.ones(2, 24)
        a = np.ones((2, DAYS))
        model = WeatherHead()
        self.assertEqual(model(h).abs().sum().item(), 0)
        self.assertEqual(model(h, inputs(a, a)).shape, (2, DAYS))
        a[1, 2] = np.nan
        with self.assertRaises(ValueError):
            inputs(a, a)

    def test_absolute_replay_tolerance(self):
        from weather_daily import matches_control
        base = np.full(DAYS, 5000.)
        self.assertTrue(matches_control(base + .0029, base.tolist()))
        self.assertFalse(matches_control(base + .004, base))
        self.assertFalse(matches_control(base, base[:1]))
        base[0] = np.inf
        self.assertFalse(matches_control(base, base))

    def test_matched_scoring(self):
        records = [dict(dates=["a", "b"], trees=[5, 6], shared=[7, 8], adjusted=[9, 10])]
        self.assertIsNone(scores(records, {})["mae"])
        self.assertEqual(scores(records, {"b": [9]}), dict(pairs=1, mae=[3, 1, 1]))

    def test_date_weighting_and_cutoff(self):
        from weather_daily import monitor
        from datetime import date
        rows = [
            dict(issue="2027-01-01", dates=["2027-01-02", "2027-01-03"],
                 trees=[1, 7], shared=[2, 7], adjusted=[3, 7]),
            dict(issue="2027-01-02", dates=["2027-01-03", "2027-01-04"],
                 trees=[5, 8], shared=[5, 9], adjusted=[5, 10]),
        ]
        seen = {day: [1] for day in rows[0]["dates"] + rows[1]["dates"]}
        r = monitor(rows, seen, date(2027, 1, 5))
        self.assertEqual((r["dates"], r["pending"], r["nextCheck"]), (2, 1, "2027-01-06"))
        self.assertEqual(r["mae"], [2.5, 3, 3.5])
        self.assertEqual(r["leads"][1], dict(n=1, mae=[6, 6, 6]))
        self.assertEqual(r["leads"][2], dict(n=0, mae=None))
        del seen["2027-01-03"]
        late = monitor(rows, seen, date(2027, 2, 5))
        self.assertEqual((late["missing"], late["missingDates"]), (2, 1))
        self.assertIsNone(late["recentMae"])
        self.assertIsNone(monitor(rows, {}, date(2027, 1, 1))["mae"])
        with self.assertRaises(ValueError):
            monitor(rows + rows, seen, date(2027, 1, 5))
