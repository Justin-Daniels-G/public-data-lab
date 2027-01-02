import csv
from datetime import date
from statistics import median
from unittest import TestCase

import numpy as np

from climate import HERE, lagged_period, index, departure


class ClimateChecks(TestCase):
    def test_month_boundaries(self):
        self.assertEqual(lagged_period(date(2027, 1, 1)), (2026, 11))
        self.assertEqual(lagged_period(date(2024, 3, 31)), (2024, 1))
        self.assertEqual(lagged_period(date(2024, 4, 1)), (2024, 2))
        self.assertEqual(index()[2024, 1], .70)
        self.assertNotIn((2026, 12), index())

    def test_trailing_only(self):
        data = np.arange(80, dtype=float)
        known = departure(data)
        self.assertEqual(known[18], 0)
        self.assertEqual(known[29], 14.5)
        data[35:] = np.nan
        np.testing.assert_array_equal(known[:35], departure(data)[:35])

    def test_same_control_and_conclusions(self):
        with (HERE/'morning-years.csv').open() as f:
            controls = list(csv.DictReader(f))
        with (HERE/'climate.csv').open() as f:
            results = list(csv.DictReader(f))
        self.assertEqual(len(results), 40)
        for base, test in zip(controls, results, strict=True):
            for key in ('site', 'year', 'used', 'windows', 'morning'):
                self.assertEqual(test[key], base[key])
        for name, wins, change in (('mei', 17, .08), ('local30', 26, -.36)):
            diff = [100*(float(r[name])/float(r['morning'])-1) for r in results]
            self.assertEqual(sum(x < 0 for x in diff), wins)
            self.assertEqual(round(median(diff), 2), change)
