from unittest import TestCase
import numpy as np
import torch
from melt import STOP, DAYS
from weather_head import training_ids, inputs, WeatherHead
from weather_daily import scores


class WeatherTests(TestCase):
    def test_no_late_labels(self):
        last = STOP - DAYS - 2
        a = np.ones((STOP, DAYS))
        a[last - 1, 0] = np.nan
        np.testing.assert_array_equal(training_ids(np.arange(last-1, last+2), a, a), [last])

    def test_mask_preserves_base(self):
        h = torch.ones(2, 24)
        a = np.ones((2, DAYS))
        model = WeatherHead()
        self.assertEqual(model(h).abs().sum().item(), 0)
        self.assertEqual(model(h, inputs(a, a)).shape, (2, DAYS))
        a[1, 2] = np.nan
        with self.assertRaises(ValueError):
            inputs(a, a)

    def test_matched_scoring(self):
        records = [dict(dates=["a", "b"], trees=[5, 6], shared=[7, 8], adjusted=[9, 10])]
        self.assertIsNone(scores(records, {})["mae"])
        self.assertEqual(scores(records, {"b": [9]}), dict(pairs=1, mae=[3, 1, 1]))
