from unittest import TestCase
from datetime import datetime, timezone
import numpy as np
from daily import read
from intervals import forecast
from melt import archive, features, SITES, ROOT
from pooled import load, predict, evaluate, REPORT, WEIGHTS
from pooled_daily import score, issue


class SharedTests(TestCase):
    def test_same_windows(self):
        reference = read(ROOT / "runoff.json")
        result = read(REPORT)
        self.assertEqual(
            read(WEIGHTS)["examples"], sum(reference[s]["examples"] for s in SITES)
        )
        for s in SITES:
            for year, r in result[s].items():
                expected = reference[s]["runs"][year]["All"]
                self.assertEqual(
                    (r["n"], r["trees"]["mae"]),
                    (expected["n"], expected["models"]["Boosted trees"]["mae"]),
                )
        for year, r in evaluate(load(), "roaring").items():
            self.assertAlmostEqual(
                r["shared"]["mae"],
                result["roaring"][str(year)]["shared"]["mae"],
                places=2,
            )

    def test_cutoff(self):
        rows = archive("clear")
        net = load()

        def run(data):
            x, q, _ = features(data)
            return predict(net, "clear", x, q, np.array([5100]))

        np.testing.assert_array_equal(run(rows), run(rows[:5101]))

    def test_pairing(self):
        rows = archive("eagle")
        now = datetime(2027, 1, 1, 12, tzinfo=timezone.utc)
        source = forecast("eagle", rows, now)
        net = load()
        r = issue(net, "eagle", rows, source, now.date())
        self.assertIsNone(score([r], {})["mae"])
        self.assertEqual(score([r], {r["dates"][0]: [r["trees"][0]]})["mae"][0], 0)
        source["snapshot"] = "mismatch"
        with self.assertRaises(ValueError):
            issue(net, "eagle", rows, source, now.date())
