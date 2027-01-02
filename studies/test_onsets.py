import json
from unittest import TestCase

import numpy as np

from onsets import DAY, ERRORS, HERE, START, analyze, fingerprint, pool


def evaluate(flow, forecasts, ids=(0,)):
    q = np.asarray(flow, dtype=float)
    y = np.lib.stride_tricks.sliding_window_view(q[3:], 5)
    return analyze({'model': forecasts}, q, ids, y, 10.)


class OnsetTests(TestCase):
    def test_exclude_high_or_missing_history_through_issue(self):
        for day in range(3):
            for value in (10., 12., np.nan):
                with self.subTest(day=day, value=value):
                    flow = [1.] * 8
                    flow[day] = value
                    result = evaluate(flow, [[10.] * 5])
                    self.assertEqual(result['incomplete'], int(np.isnan(value)))
                    self.assertEqual(result['eligible'], 0)
                    self.assertEqual(result['models']['model']['false_alarms'], 0)

    def test_multiple_windows_one_date(self):
        # First day at the threshold is three, two and one day from the issues.
        result = evaluate([1, 1, 1, 1, 1, 10, 12, 1, 1, 1],
                          [[1, 1, 1, 1, 10], [1, 10, 11, 1, 1], [10, 12, 1, 1, 1]],
                          ids=(0, 1, 2))
        model = result['models']['model']
        self.assertEqual(result['crossings'], 3)
        self.assertEqual(result['dates'], [str(START + 5 * DAY)])
        self.assertEqual(model['hits'], 3)
        self.assertEqual(model['caught_dates'], 1)
        self.assertEqual(model['exact_dates'], 1)
        self.assertEqual(model['within_one_dates'], 1)
        self.assertEqual(model['early_dates'], 1)
        # Accurate near issue and early in a different window cannot be combined.
        self.assertEqual(model['early_within_one_dates'], 0)

    def test_first_crossing_and_peak_are_separate(self):
        model = evaluate([1, 1, 1, 1, 1, 10, 10, 9],
                         [[9, 10, 10, 12, 12]])['models']['model']
        self.assertEqual(model['early_within_one_dates'], 1)
        self.assertEqual(model['exact_dates'], 0)
        self.assertEqual(model['peak_day_mae'], 1)  # first tied maximum
        self.assertEqual(model['peak_bias'], 2)

    def test_misses_count_toward_peak_errors_and_pool_by_window(self):
        a = evaluate([1, 1, 1, 1, 1, 10, 10, 1, 1],
                     [[1] * 5, [1] * 5], ids=(0, 1))
        b = evaluate([1, 1, 1, 1, 1, 10, 10, 1], [[1, 1, 13, 1, 1]])
        result = pool([a, b])
        self.assertEqual(result['distinct'], 2)  # same date at two gauges
        self.assertEqual(result['crossings'], 3)
        model = result['models']['model']
        self.assertEqual(model['hits'], 1)
        self.assertEqual(model['peak_bias'], -5)
        self.assertEqual(model['peak_mae'], 7)
        self.assertEqual(model['peak_day_mae'], 1)

    def test_false_alarm_and_absent_peak_metrics(self):
        row = evaluate([1] * 8, [[1, 1, 1, 1, 10]])
        for result in (row, pool([row])):
            model = result['models']['model']
            self.assertEqual(model['false_alarms'], 1)
            self.assertEqual(model['hits'], 0)
            self.assertEqual(result['distinct'], 0)
            for metric in ERRORS:
                self.assertIsNone(model[metric])

    def test_reject_unpaired_forecasts(self):
        for forecasts in ([[1] * 4], [[1] * 5] * 2, [[np.nan] * 5], [[-2] * 5]):
            with self.assertRaises(ValueError):
                evaluate([1] * 8, forecasts)
        with self.assertRaises(ValueError):
            evaluate([1] * 9, [[1] * 5] * 2, ids=(0, 0))
        row = evaluate([1] * 8, [[1] * 5])
        with self.assertRaises(ValueError):
            pool([row, dict(row, models={})])

    def test_published_replay(self):
        data = json.loads((HERE / 'onsets.json').read_text())
        paired = json.loads((HERE / 'paired.json').read_text())
        self.assertEqual(data['fingerprint'], fingerprint())
        for year, totals in data['pooled'].items():
            for site, rows in data['sites'].items():
                base = paired['sites'][site][year]
                row = rows[year]
                self.assertEqual(row['n'], base['n'])
                self.assertEqual(row['threshold'], base['threshold'])
                self.assertEqual(row['models'].keys(), base['models'].keys())
                self.assertEqual(len(set(row['dates'])), row['distinct'])
            pooled = pool(row[year] for row in data['sites'].values())
            for name, stats in totals['models'].items():
                for metric, value in stats.items():
                    actual = pooled['models'][name][metric]
                    if metric in ERRORS and value is not None:
                        self.assertAlmostEqual(value, actual, delta=.0001)
                    else:
                        self.assertEqual(actual, value)
        replay = data['pooled']['2024']
        self.assertEqual((replay['eligible'], replay['crossings'], replay['distinct']),
                         (2590, 54, 11))
        model = replay['models']['ensemble']
        self.assertEqual((model['hits'], model['false_alarms'], model['caught_dates']),
                         (31, 20, 11))
        self.assertEqual((model['exact_dates'], model['within_one_dates'],
                          model['early_within_one_dates']), (6, 8, 4))
        self.assertEqual(data['pooled']['2026']['crossings'], 0)
