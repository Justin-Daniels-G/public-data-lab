"""Regenerate the portfolio example from the frozen 1.5 models. No live data."""
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "headwaters"))
import pooled


def build():
    site = "poudre"
    ids, x, q, y = pooled.dataset(site)
    eligible = ids[(ids + 3 >= (date(2024, 1, 1) - pooled.START).days)
                   & (ids + 7 < (date(2026, 1, 1) - pooled.START).days)]
    local = pooled.Library(pooled.archive(site))
    trees = local.forecast_batch(x[eligible], q[eligible])[:, 2]
    shared = pooled.predict(pooled.load(), site, x, q, eligible)
    actual = y[eligible]
    threshold = np.nanpercentile(q[:pooled.STOP + 1], 90)
    starts_low = q[eligible] < threshold
    rise = starts_low & (actual.max(axis=1) >= threshold)
    dates = eligible[rise]
    runs = int(bool(len(dates))) + int((np.diff(dates) > 1).sum())
    issue = date(2024, 6, 5)
    cutoff = issue - timedelta(days=2)
    i, = np.flatnonzero(eligible == (cutoff - pooled.START).days)
    result = dict(issue=str(issue), cutoff=str(cutoff), threshold=round(float(threshold), 1),
                  windows=len(eligible), starts_below=int(starts_low.sum()),
                  crossings=len(dates), consecutive_runs=runs,
                  history=q[eligible[i]-6:eligible[i]+1].tolist(), observed=actual[i].tolist())
    ref = json.loads(pooled.REPORT.read_text())[site]["2024"]
    if len(eligible) != ref["n"]:
        raise ValueError("Evaluation calendar changed")
    for key, predictions in (("trees", trees), ("shared", shared)):
        error = np.abs(predictions - actual).mean()
        np.testing.assert_allclose(error, ref[key]["mae"], atol=.003, rtol=0)
        flags = predictions.max(axis=1) >= threshold
        result[key] = dict(flow=np.rint(predictions[i]).astype(int).tolist(),
                           hits=int((rise & flags).sum()),
                           false_alarms=int((starts_low & ~rise & flags).sum()))
    return result


if __name__ == "__main__":
    print(json.dumps(build(), indent=2, allow_nan=False))
