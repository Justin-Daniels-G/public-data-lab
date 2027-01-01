"""Guard against boundary leakage and preserve both published experiment versions."""
from datetime import date
from unittest import TestCase

from daily import read
from feeds import START, DAY
from forecast_calendar import Window, FIT_END, CAL_END, select
from freeze import load
from melt import study, archive
from models import ROOT, benchmark, reference


class CalendarTests(TestCase):
    def test_year_boundary(self):
        for h in (5, 7):
            for year in (2023, 2024):
                start = date(year, 1, 1)
                end = date(year + 1, 1, 1)
                for delta in range(-3, 3):
                    cutoff = start + delta * DAY
                    w = Window(cutoff, h, FIT_END, CAL_END if year == 2024 else None)
                    self.assertEqual(w.eligible(start, end), delta >= -1)
                    self.assertEqual(w.issue, cutoff + 2 * DAY)
                    self.assertEqual(w.first_target, cutoff + 3 * DAY)
                    self.assertEqual(w.last_target, w.issue + h * DAY)
                self.assertFalse(Window(end - (h+2)*DAY, h).eligible(start, end))

    def test_no_artificial_gap_in_2026(self):
        first = (date(2025, 12, 29) - START).days
        ids, info = select([first], 2026, 2027, 5)
        self.assertEqual(ids, [first])
        self.assertEqual(info["first"]["first_target"], "2026-01-01")

    def test_frozen_replay(self):
        model, _ = load()
        report, _, _ = benchmark(reference(), frozen=model)
        self.assertEqual((report["calibration"], report["origins"]), (357, 723))
        self.assertEqual(report["periods"]["calibration"]["last"]["last_target"],
                         report["periods"]["test"]["first"]["cutoff"])
        expected = read(ROOT.parent / "studies/calendar.json")["seven"]
        for name, result in report["models"].items():
            self.assertAlmostEqual(result["mae"], expected["models"][name]["mae"], delta=.003)
            self.assertAlmostEqual(result["coverage"], expected["models"][name]["coverage"], delta=.001)

    def test_seasonal_calibration(self):
        replay = study(archive("poudre"))
        self.assertEqual(replay["calibration"], 359)
        self.assertEqual(replay["runs"][2024]["All"]["n"], 711)
        original = read(ROOT / "runoff.json")["poudre"]["widths"]
        self.assertNotEqual(replay["widths"]["Winter"], original["Winter"])
        for season in ("Spring", "Summer", "Fall"):
            self.assertEqual(replay["widths"][season], original[season])
