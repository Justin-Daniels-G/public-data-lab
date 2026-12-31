import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import lab


class TestPipeline(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "test.sqlite"
        self.h, self.b = lab.load()
        self.rows = lab.publish(self.db, self.h, self.b)

    def test_approved_totals(self):
        self.assertEqual(len(self.rows), 16)
        self.assertEqual(sum(r["households"] for r in self.rows), 1847467)
        self.assertEqual(sum(r["gap_est"] for r in self.rows), 115036)
        self.assertTrue(all(len(r["fips"]) == 5 and r["fips"].startswith("08") for r in self.rows))

    def test_order_independence(self):
        self.assertEqual(self.rows, lab.publish(self.db, self.h, self.b[::-1]))

    def test_rank_switch(self):
        conn = sqlite3.connect(self.db)
        self.addCleanup(conn.close)
        ranks = conn.execute((lab.ROOT / "sql/example.sql").read_text()).fetchall()
        self.assertEqual(ranks[0][0], "Denver")
        self.assertEqual(min(ranks, key=lambda r: r[4])[0], "Fremont")
        by_county = {row[0]: row for row in ranks}
        self.assertEqual(by_county["Denver"][4:], (9, 1, 8))
        self.assertEqual(by_county["Fremont"][4:], (1, 11, -10))
        for first, second in (("Denver", "Adams"), ("Mesa", "Morgan")):
            with self.subTest(counties=(first, second)):
                a, b = by_county[first], by_county[second]
                self.assertEqual(a[2], b[2])  # Same share without broadband.
                self.assertEqual(a[4], b[4])  # Tied share rank.
                self.assertGreater(a[3], b[3])
                self.assertLess(a[5], b[5])  # Larger count ranks first.

    def test_blocked_refresh(self):
        before = self.db.read_bytes()
        audit = lab.replay(self.db, self.h, self.b, self.rows)
        self.assertEqual(audit["unchecked_join_households"], 2182895)
        self.assertEqual(self.db.read_bytes(), before)

    def test_sql_failure_rolls_back(self):
        before = self.db.read_bytes()
        with patch.object(lab, "SCHEMA", lab.SCHEMA.replace(
                "USING (fips, period)", "ON 1=1")):
            with self.assertRaisesRegex(ValueError, "Join changed"):
                lab.publish(self.db, self.h, self.b)
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(list(self.db.parent.iterdir()), [self.db])

    def test_swapped_rates_preserve_totals_but_fail_reconciliation(self):
        before = self.db.read_bytes()
        swap = lab.replay_swap(self.db, self.h, self.b, self.rows)
        self.assertEqual((swap["county_count"], swap["households"]), (16, 1847467))
        self.assertEqual((swap["approved_gap"], swap["swapped_gap"]), (115036, 138845))
        self.assertEqual(self.db.read_bytes(), before)
        broken = lab.SCHEMA.split("CREATE VIEW")[0] + "CREATE VIEW county_gap AS " + (
            lab.ROOT / "sql/swapped_rates.sql").read_text()
        with patch.object(lab, "SCHEMA", broken):
            with self.assertRaisesRegex(ValueError, "08031 in subscribed_pct"):
                lab.publish(self.db, self.h, self.b)
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(list(self.db.parent.iterdir()), [self.db])

    def test_reconciliation_detects_errors_that_cancel_out(self):
        homes, rates = lab.normalize(self.h, self.b)
        rows = [dict(r) for r in reversed(self.rows)]
        lab.reconcile(rows, homes, rates)
        rows[0]["gap_est"] += 1
        rows[1]["gap_est"] -= 1
        with self.assertRaisesRegex(ValueError, "gap_est"):
            lab.reconcile(rows, homes, rates)

    def test_exact_half_household_rounds_up(self):
        self.h[1][1] = "5"
        self.b[0]["subscribed_pct"] = "90.0"
        self.assertEqual(lab.publish(self.db, self.h, self.b)[0]["gap_est"], 1)

    def test_duplicate_housing(self):
        with self.assertRaisesRegex(ValueError, "Duplicate housing"):
            lab.normalize(self.h + [self.h[1]], self.b)

    def test_incomplete(self):
        for h, b in ((self.h[:-1], self.b), (self.h, self.b[1:])):
            with self.assertRaisesRegex(ValueError, "Missing counties"):
                lab.normalize(h, b)

    def test_broken_key(self):
        self.b[0]["fips"] = "8001"
        with self.assertRaisesRegex(ValueError, "Invalid broadband"):
            lab.normalize(self.h, self.b)

    def test_wrong_vintage(self):
        self.b[0]["period"] = "2019-2023"
        with self.assertRaisesRegex(ValueError, "Wrong reference"):
            lab.normalize(self.h, self.b)

    def test_column_drift(self):
        self.h[0][1] = "renamed"
        with self.assertRaisesRegex(ValueError, "header"):
            lab.normalize(self.h, self.b)

    def test_unavailable_rent_and_zero(self):
        self.h[1][2] = "-666666666"
        self.h[2][2] = "0"
        result = lab.publish(self.db, self.h, self.b)
        self.assertIsNone(result[0]["rent"])
        self.assertEqual(result[1]["rent"], 0)

    def test_invalid_rates(self):
        for pct in ("", "S", "-1", "NaN", "101", "70.12"):
            self.b[0]["subscribed_pct"] = pct
            with self.assertRaisesRegex(ValueError, "invalid rate"):
                lab.normalize(self.h, self.b)

    def test_shifted_county_boundary_preserves_approved_database(self):
        before = self.db.read_bytes()
        code = "".join(self.h[1][3:])
        self.h[1][3:] = [code[:1], code[1:]]
        with self.assertRaisesRegex(ValueError, "Invalid ACS geography at row 2"):
            lab.publish(self.db, self.h, self.b)
        self.assertEqual(self.db.read_bytes(), before)

    def test_mocked_api(self):
        def mock(url, timeout):
            self.assertIn("2024/acs/acs5", url)
            self.assertIn("state:08", url)
            payload = self.h + [["Example", "50", "400", "08", "111"]]
            return io.BytesIO(json.dumps(payload).encode())
        self.assertEqual(lab.fetch_housing("mock", mock), self.h)

    def test_api_rejects_bad_rows_without_echoing_payload(self):
        for row in (None, {"message": "private-example"}, ["private-example"],
                    ["private-example", "1", "0", "08", None],
                    ["private-example", "1", "0", "0", "8001"],
                    ["private-example", 1, "0", "08", "001"],
                    ["private-example", "1", {}, "08", "001"]):
            with self.subTest(row=row):
                def mock(url, timeout):
                    return io.BytesIO(json.dumps([lab.HEADER, row]).encode())
                with self.assertRaisesRegex(ValueError, "row 2") as caught:
                    lab.fetch_housing("mock", mock)
                self.assertNotIn("private-example", str(caught.exception))

    def test_comparison_ignores_reordering_and_normalizes_missing_rent(self):
        self.h[1][2] = "-666666666"
        current = [self.h[0]] + [row.copy() for row in reversed(self.h[1:])]
        current[-1][2] = None
        self.assertEqual(lab.compare_housing(self.h, current, self.b), [])

    def test_comparison_shows_changed_fields_and_preserves_snapshot(self):
        before = self.db.read_bytes()
        current = [row.copy() for row in self.h]
        current[1][1:3] = ["188731", None]
        self.assertEqual(lab.compare_housing(self.h, current, self.b), [
            {"fips": "08001", "county": "Adams", "field": "households",
             "snapshot": 188730, "api": 188731},
            {"fips": "08001", "county": "Adams", "field": "rent",
             "snapshot": 1781, "api": None},
        ])
        self.assertEqual(self.db.read_bytes(), before)

    def test_incomplete_comparison_is_invalid(self):
        with self.assertRaisesRegex(ValueError, "Missing counties"):
            lab.compare_housing(self.h, self.h[:-1], self.b)

    def test_api_error_hides_secret(self):
        def unavailable(url, timeout):
            raise OSError(url)
        with self.assertRaises(RuntimeError) as caught:
            lab.fetch_housing("secret-example", unavailable)
        self.assertNotIn("secret-example", str(caught.exception))

    def test_published_evidence(self):
        audit = json.loads((lab.ROOT / "reports/audit.json").read_text(encoding="utf-8"))
        self.assertEqual(audit["rows"], self.rows)
        self.assertEqual(audit["swap"], lab.replay_swap(self.db, self.h, self.b, self.rows))
        self.assertEqual(audit["replay"], lab.replay(self.db, self.h, self.b, self.rows))
