"""Offline checks of issue boundaries, forecast conditioning and time conversion."""

from datetime import date, datetime, timedelta, timezone
from unittest import TestCase

import numpy as np

from feeds import START, DAY
from models import reference
from regional import DAYS, estimate, history, weather


class RegionalTests(TestCase):
    def grid(self):
        # Five Denver days spanning the 23-hour spring clock change.
        start = datetime(2026, 3, 7, 7, tzinfo=timezone.utc)

        def periods(value):
            return [
                {
                    "validTime": (start + timedelta(hours=i)).isoformat() + "/PT1H",
                    "value": value,
                }
                for i in range(119)
            ]

        return dict(
            properties=dict(
                updateTime=start.isoformat(),
                temperature=dict(uom="wmoUnit:degC", values=periods(5)),
                quantitativePrecipitation=dict(uom="wmoUnit:mm", values=periods(1)),
            )
        )

    def test_clock_and_units(self):
        grid = self.grid()
        today = date(2026, 3, 6)
        now = datetime(2026, 3, 7, 7, tzinfo=timezone.utc)
        days = weather(grid, today, now)["days"]
        self.assertEqual(days[0], ["2026-03-07", 41, round(24 / 25.4, 3)])
        self.assertEqual(days[1][2], round(23 / 25.4, 3))
        self.assertEqual(len(days), DAYS)
        with self.assertRaises(ValueError):
            weather(grid, today, now + DAY)
        with self.assertRaises(ValueError):
            weather(grid, today, now - DAY)
        grid["properties"]["temperature"]["values"].pop(2)
        with self.assertRaises(ValueError):
            weather(grid, today, now)

    def test_forecast_has_no_future_observations(self):
        rows = reference()
        at = (date(2025, 5, 21) - START).days
        data, truncated = history(rows), history(rows[: at + 1])
        wx = {"days": [[None, 55, 0.08]] * DAYS}
        for forecast in (None, wx):
            np.testing.assert_array_equal(
                estimate(data, at, at, forecast), estimate(truncated, at, at, forecast)
            )
        self.assertTrue(np.any(estimate(data, at, at, wx) != estimate(data, at, at)))
        with self.assertRaises(ValueError):
            estimate(data, at + 1, at)

    def test_missing_gauge(self):
        rows = reference()
        rows[-1][1] = None
        with self.assertRaises(ValueError):
            estimate(history(rows), len(rows) - 1, len(rows) - 1)
