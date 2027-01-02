"""Guard the issued weights and the historical replay they describe."""
from unittest import TestCase
from unittest.mock import patch

import numpy as np

import torch
import contenders
from daily import read
from forecast_calendar import select
from frozen_fresh import FrozenLead
from melt import DAYS, ROOT, SITES
from pooled import dataset


class FrozenFreshTests(TestCase):
    def test_saved_models_match_both_replays(self):
        torch.set_num_threads(1)
        report = read(ROOT.parent / 'studies' / 'paired.json')
        self.assertEqual(contenders.fingerprint(), report['fingerprint'])
        for site in SITES:
            with self.subTest(site=site):
                panel = contenders.Panel(site)
                self.assertEqual(len(panel.fresh), DAYS)
                self.assertTrue(all(isinstance(m, FrozenLead) for m in panel.fresh))
                ids, x, q, y = dataset(site)
                for year, end in [(2024, 2026), (2026, 2027)]:
                    idx = np.array(select(ids, year, end, DAYS)[0])
                    preds, _ = panel.forecast(x, q, idx, q[idx+1])
                    expected = report['sites'][site][str(year)]['models']['fresh']
                    errors = np.abs(preds['fresh'] - y[idx])
                    self.assertAlmostEqual(errors.mean(), expected['mae'], delta=0.00001)
                    np.testing.assert_allclose(errors.mean(0), expected['leads'], atol=0.00051)

    def test_missing_artifacts_cannot_trigger_a_refit(self):
        with patch('contenders.load_fresh', side_effect=FileNotFoundError):
            with self.assertRaises(FileNotFoundError):
                contenders.Panel('poudre')
