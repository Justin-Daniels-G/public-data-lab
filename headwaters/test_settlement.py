"""No network, current clock or live branch needed."""
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from daily import read, write
from feeds import DAY
import intervals
from melt import NAMES
from settlement import SCHEMA, available, check, preserve_inputs
import weather_daily as wx


class SettlementTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.today = date(2027, 1, 4)
        self.dates = [str(self.today + i * DAY) for i in range(-2, 3)]
        self.row = dict(site="clear", issue="2027-01-01", dates=self.dates,
                        cutoff="2026-12-30", snapshot="b"*64, schema=SCHEMA)
        self.runoff = self.folder / "runoff/1.4/clear"
        self.weather = self.folder / "weather/1.6"
        self.path = self.weather / "clear/issues/2027-01-01.json"
        self.encoder = wx.digest(wx.WEIGHTS)
        write(self.weather / "weights.json", dict(base=self.encoder, examples=5))
        write(self.weather / "breakdown.json", {})
        self.weights = wx.digest(self.weather / "weights.json")
        self.record = dict(self.row, version="1.6", base=self.encoder, weights=self.weights,
                           trees=[8]*5, shared=[10]*5, adjusted=[12]*5,
                           weather=dict(days=[[d, 30, 0] for d in self.dates]))
        write(self.path, self.record, True)

    def test_weather_outage_and_late_reading(self):
        original = self.path.read_bytes()
        write(self.folder / "pooled/1.5/clear/issues/2027-01-04.json", {})
        write(self.runoff / "observations.json", {})
        with patch.object(wx, "SITES", ["clear"]), patch.object(wx, "datetime") as clock, \
                patch.object(wx, "read_csv", return_value=[]), \
                patch.object(wx, "outlook", side_effect=OSError("offline")):
            clock.now.return_value = datetime(2027, 1, 4, 16, tzinfo=timezone.utc)
            wx.publish(self.folder)
            first = read(self.weather / "latest.json")["sites"]["clear"]
            self.assertEqual(first["monitor"]["missing"], 1)
            self.assertEqual(first["withheld"], "Weather outlook unavailable")
            write(self.runoff / "observations.json", {"2027-01-02": [11], "2027-01-03": [999]})
            wx.publish(self.folder)
            result = read(self.weather / "latest.json")
            self.assertEqual(result["missing"], ["clear"])
            s = result["sites"]["clear"]
            self.assertEqual((s["pairs"], s["mae"]), (1, [3, 1, 1]))
            self.assertEqual(s["monitor"]["latest"], "2027-01-02")
            self.assertEqual(s["monitor"]["pending"], 4)
            self.assertEqual(self.path.read_bytes(), original)

    def test_restore_after_dated_issue_before_latest(self):
        previous = self.runoff / "issues/2027-01-01.json"
        curves = {k: dict(flow=[10]*5, lower=[1]*5, upper=[20]*5) for k in NAMES}
        write(previous, dict(self.row, version="1.4", models=curves), True)
        original = previous.read_bytes()
        with patch.object(intervals, "SITES", ["clear"]), patch.object(intervals, "datetime") as clock, \
                patch.object(intervals, "forecast", side_effect=AssertionError("duplicate")):
            clock.now.return_value = datetime(2027, 1, 1, 16, tzinfo=timezone.utc)
            intervals.refresh(self.folder)
        self.assertEqual(read(self.runoff / "latest.json")["current"], read(previous))
        self.assertEqual(previous.read_bytes(), original)

    def test_gauge_without_station_data(self):
        seen = {}
        props = dict(monitoring_location_id="USGS-06719505", parameter_code="00060",
                     statistic_id="00003", unit_of_measure="ft^3/s", time=self.dates[0],
                     approval_status="Provisional", value=42)
        feed = dict(links=[], features=[dict(properties=props)])
        with patch.object(intervals, "flow_feed", return_value=feed):
            intervals.settle("clear", [self.row], self.today, seen, [])
            props["value"] = 99
            intervals.settle("clear", [self.row], self.today, seen, [])
        self.assertEqual(seen, {"2027-01-02": [42, "Provisional"]})
        self.assertFalse(available(seen, self.today - DAY))

    def test_archive_compatibility(self):
        def verify(row):
            check(row, "clear", "1.6", weights=self.weights, base=self.encoder)
        verify(self.record)
        for key, bad in dict(site="eagle", version="2", schema="other", base="changed",
                             weights="changed", cutoff="2026-12-31", dates=self.dates[::-1],
                             shared=[1], trees=[float("nan")]*5).items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify(dict(self.record, **{key: bad}))
        with self.assertRaises(ValueError):
            preserve_inputs(self.runoff, [], self.record)
