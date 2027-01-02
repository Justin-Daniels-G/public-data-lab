import json
from unittest import TestCase
import numpy as np
from paired_replay import HERE, intervals, fingerprint


class ComparisonTests(TestCase):
    def test_constant_gap(self):
        ids = np.array([0, 1, 32, 45, 98])
        self.assertEqual(intervals(np.full((5, 1), 4.), ids, 30), [[4., 4.]])

    def test_published_controls(self):
        report = json.loads((HERE/'paired.json').read_text())
        self.assertEqual(report['fingerprint'], fingerprint())
        reference = json.loads((HERE/'calendar.json').read_text())['five']
        for site, runs in report['sites'].items():
            for year, result in runs.items():
                tree = result['models']['trees']
                expected = reference[site]['runs'][year]
                self.assertEqual(expected['n'], result['n'])
                self.assertAlmostEqual(expected['models']['Boosted trees']['mae'],
                                       tree['mae'], delta=.0001)
                self.assertEqual(len(result['seedMAE']), 5)
                self.assertEqual(tree['ci']['30'], [0., 0.])
                self.assertGreater(result['models']['persistence']['mae'], tree['mae'])
