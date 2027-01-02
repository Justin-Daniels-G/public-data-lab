"""Offline regression tests. No synthetic observation leaves the temporary directory."""
from datetime import datetime, timedelta, timezone
from http.client import IncompleteRead
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import feeds
import field_trial as trial
from daily import read, write
from intervals import forecast, STATIONS
from melt import archive
from settlement import preserve_inputs


class TrialTest(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.clock = datetime(2027, 1, 1, 16, tzinfo=timezone.utc)
        self.site = 'poudre'
        self.source = self.folder / 'runoff/1.4/poudre'
        self.trial = self.folder / 'trial/1.7/poudre'
        self.path = self.trial / 'issues/2027-01-01.json'

    def setup_source(self):
        rows = archive(self.site)
        original = forecast(self.site, rows, self.clock)
        preserve_inputs(self.source, rows, original)
        write(self.source / 'issues' / self.path.name, original, True)

    def feed(self, value):
        props = dict(monitoring_location_id=STATIONS[self.site][0],
                     parameter_code='00060', statistic_id='00003', unit_of_measure='ft^3/s',
                     time='2026-12-31', value=value, approval_status='Provisional')
        return dict(links=[], features=[dict(properties=props)])

    def publish(self, value):
        with patch.object(trial, 'SITES', [self.site]), patch.object(
                trial, 'now', return_value=self.clock), patch.object(
                trial, 'flow_feed', return_value=self.feed(value)):
            trial.publish(self.folder)
        return read(self.trial.parent/'latest.json')['sites'][self.site]

    def test_revision_and_new_issue_failure(self):
        self.setup_source()
        first = self.publish(33)
        self.assertEqual(first['freshUsed'], 1)
        self.assertIsNone(first['mae'])
        self.assertEqual(first['pending'], 5)
        saved = self.path.read_bytes()
        self.clock += timedelta(minutes=5)
        self.assertEqual(first, self.publish(88))
        with patch.object(trial, 'now', return_value=self.clock), patch.object(
                trial, 'flow_feed', return_value=self.feed(99)):
            obs = trial.probe(self.trial, self.clock.date(), self.site)
            self.assertEqual(obs['observation']['flow'], 33)
        self.clock += timedelta(days=3)
        write(self.source/'observations.json', {'2027-01-02': [14], '2027-01-03': [12345]})
        after = self.publish(None)
        self.assertEqual((after['dates'], after['pairs'], after['pending']), (1, 1, 4))
        self.assertEqual(self.path.read_bytes(), saved)

    def test_missing_and_future_receipts(self):
        self.setup_source()
        r = self.publish(None)['current']
        self.assertEqual(r['receipt']['state'], 'ok')
        self.assertEqual(r['curves']['trees'], r['curves']['fresh'])
        with self.assertRaises(ValueError):
            trial.validate(r, self.site, self.clock.date(), 'other')
        r['receipt']['checked'] = '2027-01-02T16:00:00+00:00'
        with self.assertRaises(ValueError):
            trial.validate(r, self.site, self.clock.date(), r['fingerprint'])

    def test_probe_timeout_and_incomplete_read_keep_forecast(self):
        self.setup_source()
        failures = [TimeoutError(), IncompleteRead(b'partial')]
        with patch.object(trial, 'SITES', [self.site]), patch.object(
                trial, 'now', return_value=self.clock), patch(
                'feeds.urlopen', side_effect=failures) as fetch, patch('feeds.time.sleep') as sleep:
            trial.publish(self.folder)
        self.assertEqual([c.kwargs['timeout'] for c in fetch.call_args_list], [9, 9])
        self.assertNotIn('_timeout', fetch.call_args.args[0].full_url)
        self.assertNotIn('_delays', fetch.call_args.args[0].full_url)
        sleep.assert_called_once_with(1)
        r = read(self.path)
        self.assertEqual(r['receipt']['state'], 'unavailable')
        self.assertIsNone(r['receipt']['observation'])
        self.assertEqual(r['curves']['trees'], r['curves']['fresh'])

    def test_malformed_response_is_unavailable(self):
        with patch.object(trial, 'now', return_value=self.clock), patch.object(
                trial, 'flow_feed', return_value={'links': [], 'features': {}}):
            receipt = trial.probe(self.trial, self.clock.date(), self.site)
        self.assertEqual(receipt['state'], 'unavailable')
        self.assertIsNone(receipt['observation'])

    def test_default_feed_retries(self):
        responses = [BytesIO(b'{'), IncompleteRead(b'partial'), BytesIO(b'{}')]
        with patch('feeds.urlopen', side_effect=responses) as fetch, patch(
                'feeds.time.sleep') as sleep:
            self.assertEqual(feeds.get('https://example.org'), {})
        self.assertEqual([c.kwargs['timeout'] for c in fetch.call_args_list], [70, 70, 70])
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [2, 8])

    def test_invalid_snapshot(self):
        self.setup_source()
        (self.source/'snapshots/2027-01-01.csv').write_text('changed\n')
        self.assertIsNone(self.publish(10)['current'])
        self.assertFalse(self.path.exists())

    def test_target_weighting(self):
        def row(dates, values):
            return dict(dates=dates, receipt=dict(observation=None),
                        curves={key: values for key in trial.NAMES})
        a, b = '2026-12-29', '2026-12-30'
        s = trial.score([row([a,b],[0,6]),row([b],[2])], {a:[0],b:[0]}, self.clock.date())
        self.assertEqual(s['mae']['trees'], 2)
        self.assertEqual(s['leads'][0]['mae']['trees'], 1)
        self.assertEqual(s['leads'][1]['mae']['trees'], 6)
