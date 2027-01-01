from datetime import date, datetime, timezone
from unittest import TestCase
from unittest.mock import patch
import numpy as np
from feeds import DAY, START
from paired import STOP, examples, infer, records, restore, windows, weather_features
from shadow import LABELS, score, issue


class PairedChecks(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = records()["poudre"]
        cls.net = restore()

    def test_locked_training_dates(self):
        a = examples(self.rows, "poudre")
        b = examples(self.rows[: STOP + 1], "poudre")
        for u, v in zip(a, b):
            np.testing.assert_array_equal(u, v)

    def test_causal_inputs_and_forecast_switch(self):
        at = 5100
        x = windows(self.rows[:at], "poudre")[-1:]
        np.testing.assert_array_equal(x[0], windows(self.rows, "poudre")[at - 10])
        wx = weather_features(np.full((1, 5), 60), np.full((1, 5), 0.2))
        self.assertTrue(np.isfinite(infer(self.net, x)).all())
        self.assertFalse(np.allclose(infer(self.net, x), infer(self.net, x, wx)))
        with self.assertRaises(ValueError):
            issue(
                self.net,
                "poudre",
                {"basin": "clear", "forecast": {}},
                self.rows,
                datetime.now(timezone.utc),
            )

    def test_artifact_integrity(self):
        with patch("paired.digest", return_value="mismatch"):
            with self.assertRaises(ValueError):
                restore()

    def test_missing_dates_block_trend(self):
        days = [str(date(2025, 1, 1) + i * DAY) for i in range(28)]
        issues = [
            dict(dates=[d], predictions={k: [10 + i] for i, k in enumerate(LABELS)})
            for d in days
        ]
        truth = {d: [10, "Approved"] for d in days}
        self.assertEqual(score(issues, {})["mae"], {})
        result = score(issues, truth)
        self.assertEqual(result["pairs"], 28)
        self.assertEqual(result["trend"][-1]["error"], 1.0)
        del truth[days[10]]
        self.assertEqual(score(issues, truth)["trend"], [])
