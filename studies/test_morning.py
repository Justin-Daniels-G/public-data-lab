"""Guard the frozen input dates, fallback, comparisons and strictly early starts."""
import csv
from datetime import date
import hashlib
import json
from unittest import TestCase

import numpy as np

from morning_replay import HERE, load_samples, train_ids, run
from morning_model import augment, fingerprint
from melt import STOP, DAYS, SITES
from feeds import START
from pooled import dataset


class MorningTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads((HERE/'morning.json').read_text())

    def test_input_alignment(self):
        for site in SITES:
            path = HERE/'inputs'/'morning'/f'{site}.csv'
            info = self.report['inputs'][site]
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), info['sha256'])
            ids, x, q, y = dataset(site)
            samples = load_samples(path, len(q))
            ix = train_ids(ids, samples)
            self.assertEqual(len(ix), info['training'])
            self.assertLessEqual(ix[-1]+DAYS+2, STOP)
            self.assertTrue(np.isfinite(samples[ix+2]).all())
            if site == 'poudre':
                d = (date(2024, 6, 5)-START).days
                np.testing.assert_array_equal(samples[d], [163, 249, 610])
                np.testing.assert_array_equal(y[d-2], q[d+1:d+6])
                self.assertEqual(q[d-2], 115)

    def test_replay(self):
        self.assertEqual(fingerprint(), self.report['fingerprint'])
        current = run()
        for site, runs in current['sites'].items():
            for period, r in runs.items():
                stored = self.report['sites'][site][period]
                for name, result in r['models'].items():
                    ref = stored['models'][name]
                    np.testing.assert_allclose(result['leads'], ref['leads'], atol=.00051)
                    self.assertAlmostEqual(result['mae'], ref['mae'], delta=.00051)
                self.assertEqual(r['audit']['dates'], stored['audit']['dates'])
                self.assertEqual(r['used'], stored['used'])

    def test_reject_incomplete_samples(self):
        for invalid in (np.nan, 0, -1, np.inf):
            with self.assertRaises(ValueError):
                augment(np.ones((1,13)), np.array([5]), np.array([[4, invalid, 6]]))

    def test_rolling_control(self):
        with (HERE/'water-years.csv').open() as f:
            controls = {(r['site'], r['year']):r for r in csv.DictReader(f) if r['model']=='trees'}
        with (HERE/'morning-years.csv').open() as f:
            for row in csv.DictReader(f):
                control = controls.pop((row['site'], row['year']))
                self.assertEqual(row['windows'], control['windows'])
                self.assertAlmostEqual(float(row['trees']), float(control['mae']), delta=.0001)
        self.assertFalse(controls)
