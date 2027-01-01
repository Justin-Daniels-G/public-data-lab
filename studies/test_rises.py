import csv
import json
import unittest

import numpy as np
from evidence import ROOT, build, external
from rises import inputs, EXAMPLE, probabilities, split


class Checks(unittest.TestCase):
    def test_case_and_comparison(self):
        d = build()
        self.assertEqual(d["training"]["similar_runs"], 4)
        self.assertEqual(d["morning"][96], 610)
        self.assertEqual(d["external"]["poudre"]["observed"][2], 987)
        previous = json.loads((ROOT / "rises.json").read_text())
        with (ROOT / "water-years.csv").open() as f:
            rows = [r for r in csv.DictReader(f) if r["site"] == "poudre" and r["model"] == "trees"]
        self.assertEqual(len(rows), 10)
        for r in rows:
            new = previous["years"][r["year"]]
            self.assertEqual(new["n"], int(r["windows"]))
            self.assertEqual(new["models"]["current"]["mae"], float(r["mae"]))

    def test_ledger_rejects_late_and_missing(self):
        with (ROOT / "noaa-hourly.csv").open() as f:
            rows = list(csv.DictReader(f))
        with self.assertRaises(ValueError):
            external(rows[1:])
        rows[0]["uploaded"] = "2024-06-05T16:00:00Z"
        with self.assertRaises(ValueError):
            external(rows)

    def test_time_and_target_isolation(self):
        valid, x, q, y, _ = inputs()
        train, test, boundary = split(valid, 2024)
        self.assertLessEqual(train[-1]+7, test[0])
        i = EXAMPLE
        self.assertEqual(q[i], 115)
        self.assertAlmostEqual(np.expm1(x["yesterday"][i,-2]), 138)
        self.assertAlmostEqual(np.expm1(x["upstream"][i,-2]), 1280)
        threshold = np.nanquantile(q[:boundary+1], .9)
        args = (train, test, threshold)
        _, _, freq, pred = probabilities(x["current"], q, y, *args)
        changed = y.copy()
        changed[test] = 1e5
        _, _, b, c = probabilities(x["current"], q, changed, *args)
        np.testing.assert_array_equal(freq, b)
        np.testing.assert_allclose(pred, c)
