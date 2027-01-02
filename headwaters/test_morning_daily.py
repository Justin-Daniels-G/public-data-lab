"""Offline issue, evidence, fallback and settlement checks."""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np

import morning_daily as daily
from daily import read, write
from feeds import csv_text
from melt import archive


class MorningTest(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.clock = datetime(2027, 1, 1, 16, tzinfo=timezone.utc)
        self.day = self.clock.date()
        self.site = 'poudre'
        self.root = self.folder / 'morning/1.0'
        self.issue = self.root / 'poudre/issues/2027-01-01.json'
        self.control = self.folder / 'trial/1.7/poudre/issues/2027-01-01.json'
        self.runoff = self.folder / 'runoff/1.4/poudre'
        self.snapshot = self.runoff / 'snapshots/2027-01-01.csv'
        for where, attr, value in (
                (daily, 'ROOT', self.folder / 'headwaters'), (daily, 'SITES', [self.site]),
                (daily, 'now', lambda: self.clock), (daily.trial, 'fingerprint', lambda: 'v17'),
                (daily.morning_model, 'fingerprint', lambda: 'v10')):
            p = patch.object(where, attr, value)
            p.start()
            self.addCleanup(p.stop)
        write(self.folder/'studies/morning.json', dict(fingerprint='v10'))
        write(self.folder/'studies/paired.json', dict(fingerprint='v17'))

    def source(self):
        self.snapshot.parent.mkdir(parents=True)
        self.snapshot.write_text(csv_text(archive(self.site)))
        curves = {k: [40] * 5 for k in daily.trial.NAMES}
        curves['fresh'] = [41] * 5
        checked = self.clock.isoformat()
        receipt = dict(checked=checked, day='2026-12-31', observation=dict(flow=44, received=checked))
        write(self.control, dict(site=self.site, issue=str(self.day), version='1.7', utc=checked,
                                 fingerprint='v17', cutoff='2026-12-30', receipt=receipt,
                                 dates=[f'2027-01-0{i}' for i in range(2, 7)], curves=curves,
                                 snapshot=sha256(self.snapshot.read_bytes()).hexdigest()))

    def feed(self):
        def feature(hour, value):
            return dict(properties=dict(
                monitoring_location_id=daily.STATIONS[self.site][0], parameter_code='00060',
                statistic_id='00011', unit_of_measure='ft^3/s', qualifier=['REVISED'],
                time=f'{self.day}T{hour}:00:00+00:00', value=str(value)))
        return dict(features=[feature('14', 50), feature('02', 40), feature('08', 43)], links=[])

    def publish(self):
        daily.publish(self.folder)
        return read(self.root/'latest.json')['sites'][self.site]

    def test_immutable_issue_and_matched_scores(self):
        self.source()
        saved = self.control.read_bytes()
        with patch.object(daily, 'get', return_value=self.feed()) as fetch, patch.object(
                daily.morning_model, 'predict', return_value=np.array([[52.] * 5])) as model:
            first = self.publish()
            self.assertEqual(first['morningUsed'], 1)
            self.assertEqual(first['current']['curves']['repeat'], [50.] * 5)
            self.assertEqual(first['current']['curves']['morning'], [52.] * 5)
            self.assertEqual(model.call_args.args[-1].tolist(), [[40, 43, 50]])
            self.assertEqual(fetch.call_args.kwargs['datetime'],
                             '2027-01-01T02:00:00Z/2027-01-01T14:00:00Z')
            issued = self.issue.read_bytes()
            self.assertEqual(first, self.publish())
            self.clock = self.clock.replace(day=4)
            write(self.runoff/'observations.json', {'2027-01-02': [55], '2027-01-03': [99]})
            scored = self.publish()
            self.assertEqual((scored['pairs'], scored['pending']), (1, 4))
            expected = {k:15 for k in daily.trial.NAMES}
            expected.update(fresh=14, morning=3, repeat=5)
            self.assertEqual(scored['mae'], expected)
            self.assertEqual(first['current']['primary'], 'morning')
            self.assertEqual(len(first['current']['curves']), 9)
            self.assertEqual(first['priorUsed'], 1)
            self.assertEqual(first['current']['dailyReceipt'], read(self.control)['receipt'])
            fetch.assert_called_once()
            model.assert_called_once()
            self.assertEqual(issued, self.issue.read_bytes())
            self.assertEqual(saved, self.control.read_bytes())

    def test_incomplete_and_rejected_series(self):
        for reason in ('missing', 'duplicate', 'next', 'flag', 'unit', 'zero', 'nan', 'shift'):
            with self.subTest(reason=reason):
                data = self.feed()
                features = data['features']
                p = features[0]['properties']
                if reason == 'missing':
                    features.pop()
                elif reason == 'duplicate':
                    features.append(features[0])
                elif reason == 'next':
                    data['links'].append(dict(rel='next'))
                elif reason == 'flag':
                    p['qualifier'] = ['ICE']
                elif reason == 'unit':
                    p['unit_of_measure'] = 'ft'
                elif reason == 'shift':
                    p['time'] = '2027-01-01T13:59:59Z'
                else:
                    p['value'] = 0 if reason == 'zero' else 'nan'
                with patch.object(daily, 'get', return_value=data):
                    receipt = daily.probe(self.site, self.day)
                self.assertIsNone(receipt['observation'])
                self.assertEqual(receipt['state'], 'missing' if reason in ('missing', 'shift')
                                 else 'rejected')

    def test_unavailable_uses_fresh(self):
        self.source()
        with patch.object(daily, 'get', side_effect=TimeoutError()), patch.object(
                daily.morning_model, 'predict') as model:
            result = self.publish()
            self.assertEqual(result['morningUsed'], 0)
            self.assertEqual(result['current']['receipt']['state'], 'unavailable')
            for key in ('repeat', 'morning'):
                self.assertEqual(result['current']['curves'][key], [41] * 5)
            model.assert_not_called()

    def test_locks_control_and_snapshot(self):
        with patch.object(daily, 'get') as fetch:
            self.assertIsNone(self.publish()['current'])
            self.source()
            self.snapshot.write_text('changed')
            self.assertIsNone(self.publish()['current'])
            for path in ('paired', 'morning'):
                lock = self.folder / 'studies' / (path + '.json')
                saved = read(lock)
                write(lock, dict(fingerprint='changed'))
                with self.assertRaises(ValueError):
                    self.publish()
                write(lock, saved)
            self.assertFalse(self.issue.exists())
            fetch.assert_not_called()

    def test_no_early_or_rolled_over_issue(self):
        with patch.object(daily, 'get', return_value=self.feed()) as fetch:
            with patch.object(daily, 'now', return_value=self.clock.replace(hour=13)):
                with self.assertRaises(ValueError):
                    self.publish()
            fetch.assert_not_called()
            with patch.object(daily, 'now', side_effect=[self.clock, self.clock.replace(day=2)]):
                with self.assertRaises(ValueError):
                    daily.probe(self.site, self.day)
