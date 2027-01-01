"""Run from the repository root with python -m unittest discover -s studies."""
import unittest
import numpy as np
from datetime import date
from water_years import START, metrics, split


class ReplayTests(unittest.TestCase):
    def test_reporting_delay(self):
        boundary = (date(2023, 9, 30) - START).days
        train, test, _ = split(np.arange(boundary - 10, boundary + 367), 2024)
        self.assertEqual(train[-1] + 7, test[0])
        self.assertEqual(test[0], boundary)
        self.assertEqual(test[-1] + 7, boundary + 366)

    def test_crossing_requires_a_below_threshold_start(self):
        y = np.array([[3, 5], [8, 3], [2, 2], [1, 7]])
        p = np.array([[6, 2], [9, 3], [2, 5], [3, 4]])
        r = metrics(p, y, np.array([2, 5, 2, 1]), 5)
        self.assertEqual((r["high_n"], r["crossings"], r["detected"], r["false_alarms"]),
                         (3, 2, 1, 1))
        self.assertAlmostEqual(r["peak_bias"], -1/3, places=4)
        self.assertAlmostEqual(r["peak_day_error"], 1/3, places=4)

    def test_quiet_year(self):
        y = np.ones((3, 5))
        result = metrics(y, y, np.ones(3), 5)
        self.assertIsNone(result["peak_bias"])
        self.assertIsNone(result["high_mae"])
        self.assertEqual(result["other_mae"], 0)
