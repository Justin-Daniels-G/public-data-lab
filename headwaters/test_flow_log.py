"""Keep frozen numeric splits independent of vector math dispatch."""
from unittest import TestCase
from unittest.mock import patch
import numpy as np
from flow_log import log_flow
from contenders import augment
from morning_model import augment as with_morning


class LogTests(TestCase):
    def test_scalar_and_batch_logs_are_identical(self):
        a = np.array([[39.4, 610., 0.], [np.nan, 987., 39.4]])
        self.assertEqual(log_flow(a).shape, a.shape)
        self.assertEqual(log_flow(a)[0, 0], 3.6988297849671046)
        self.assertEqual(log_flow(a)[1, 2], log_flow(a[0, 0]))
        self.assertTrue(np.isnan(log_flow(a)[1, 0]))
        self.assertEqual(log_flow(a)[0, 2], 0.)

    def test_branch_inputs_do_not_use_vector_log(self):
        x = np.zeros((1, 13))
        q = np.array([115.])
        with patch.object(np, 'log1p', side_effect=AssertionError):
            a = augment(x, q, np.array([610.]))
            b = with_morning(x, q, np.array([[163., 249., 610.]]))
        np.testing.assert_array_equal(a, b[:, :15])
