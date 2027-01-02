"""CPU-independent log features for discharge measurements used at tree splits."""
from decimal import Decimal, localcontext
from functools import lru_cache

import numpy as np


@lru_cache(maxsize=16384)
def _one(value):
    # Avoid an architecture-specific vector approximation choosing a different
    # child for the same measurement when a split sits on the last binary digit.
    with localcontext() as context:
        context.prec = 60
        return float((Decimal.from_float(value) + 1).ln())


def log_flow(values):
    values = np.asarray(values, dtype=float)
    unique, inverse = np.unique(values.ravel(), return_inverse=True)
    logs = np.array([_one(float(v)) if np.isfinite(v) and v >= 0 else np.nan for v in unique])
    return logs[inverse].reshape(values.shape)
