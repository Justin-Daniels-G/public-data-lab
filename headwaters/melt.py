"""Matched snow ablation experiment and lead-specific empirical intervals."""

import json
from datetime import date
import numpy as np
from feeds import DAY, START, read_csv
from regional import DAYS, history, ROOT
from forecast_calendar import select

VERSION = "1.4"
SITES = {
    "poudre": "reference",
    "clear": "golden",
    "eagle": "eagle",
    "roaring": "roaring",
}
STOP = (date(2022, 12, 31) - START).days
NAMES = ("Standard", "Snow-aware", "Boosted trees", "Blend")
SEASONS = ("Winter", "Spring", "Summer", "Fall")


def archive(site):
    return [
        row
        for path in sorted((ROOT / SITES[site]).glob("*.csv"))
        for row in read_csv(path)
    ]


def season(target):
    return SEASONS[(target.month % 12) // 3]


def features(rows, *, start=START):
    x, q, y, _, _, _ = history(rows, start=start)
    snow = np.array([r[2] for r in rows], float)
    temp = np.array([r[3] for r in rows], float)
    melt = np.full((len(x), 3), np.nan)
    peak = np.lib.stride_tricks.sliding_window_view(snow, 60).max(1)
    thaw = np.maximum(temp - 32, 0) * (snow > 0)
    melt[59:, 0] = np.maximum(0, snow[52:-7] - snow[59:]) / 3
    melt[59:, 1] = 1.5 * (peak - snow[59:]) / np.maximum(peak, 1)
    melt[59:, 2] = np.lib.stride_tricks.sliding_window_view(thaw, 14).mean(1)[46:] / 10
    return np.column_stack((x, melt)), q, y


class Library:
    def __init__(self, rows):
        x, q, y = features(rows)
        # Both searches use the same historical dates. An example needs all five labels.
        ids = np.arange(len(y))
        ix = ids[
            (ids + DAYS + 2 <= STOP)
            & np.isfinite(x[: len(ids)]).all(1)
            & np.isfinite(y).all(1)
        ]
        if len(ix) < 400:
            raise ValueError("Not enough historical examples")
        self.x = x[ix]
        self.change = np.log1p(y[ix]) - np.log1p(q[ix, None])
        self.last_target = START + int(ix[-1] + 2 + DAYS) * DAY

    def fit_trees(self):
        """One deterministic median model per lead using only the analogue training rows."""
        from sklearn.ensemble import HistGradientBoostingRegressor
        from threadpoolctl import threadpool_limits

        with threadpool_limits(limits=1, user_api="openmp"):
            self.trees = [
                HistGradientBoostingRegressor(
                    loss="absolute_error",
                    max_leaf_nodes=12,
                    min_samples_leaf=40,
                    learning_rate=0.06,
                    max_iter=80,
                    l2_regularization=1.0,
                    early_stopping=False,
                    random_state=42,
                ).fit(self.x, target)
                for target in self.change.T
            ]
        return self

    def forecast_batch(self, x, q):
        """Expose the tree and the equal-weight blend alongside both historical methods."""
        from threadpoolctl import threadpool_limits

        if not hasattr(self, "trees"):
            self.fit_trees()
        analogues = np.stack([self.predict(a, b) for a, b in zip(x, q)])
        with threadpool_limits(limits=1, user_api="openmp"):
            changes = np.column_stack([model.predict(x) for model in self.trees])
        trees = np.maximum(0, np.expm1(np.log1p(q[:, None]) + changes))
        blend = (trees + analogues[:, 0]) / 2
        return np.concatenate((analogues, trees[:, None, :], blend[:, None, :]), axis=1)

    def predict(self, x, q):
        if not np.isfinite(x).all() or not np.isfinite(q):
            raise ValueError("Incomplete recent station inputs")
        squares = (self.x - x) ** 2
        base = squares[:, :10].sum(1)
        result = []
        for dist in (base, base + squares[:, 10:].sum(1)):
            near = np.argpartition(dist, 39)[:40]
            result.append(np.median(self.change[near], axis=0))
        return np.maximum(0, np.expm1(np.log1p(q) + np.array(result)))


def bounds(pred, widths):
    center = np.log1p(pred)
    return np.maximum(0, np.expm1(center - widths)), np.expm1(center + widths)


def stats(pred, truth, widths):
    lo, hi = bounds(pred, widths)
    width = hi - lo
    miss = np.maximum(lo - truth, 0) + np.maximum(truth - hi, 0)

    def avg(x):
        return round(float(x.mean()), 4)

    return dict(
        mae=avg(abs(pred - truth)),
        bias=avg(pred - truth),
        coverage=avg((lo <= truth) & (truth <= hi)),
        width=avg(width),
        intervalScore=avg(width + 10 * miss),
    )


def adaptive(widths, errors, origins, cutoff):
    """Update candidate ranges using only fully settled windows, lag included."""
    eligible = np.searchsorted(origins, cutoff - DAYS - 2, side="right")
    if eligible < 60:
        raise ValueError("Too few prior complete forecasts")
    recent = errors[max(0, eligible - 120) : eligible, 2:]
    rank = int(np.ceil(0.8 * (len(recent) + 1))) - 1
    updated = np.array(widths, dtype=float, copy=True)
    # Preserve historical seasonal widths as a floor in volatile conditions.
    updated[2:] = np.maximum(updated[2:], np.sort(recent, axis=0)[rank])
    return updated


def retrace(lib, x, q, y):
    """Replay the frozen models on complete windows after training."""
    ids = np.arange(len(y))
    use = ids[(ids > STOP) & np.isfinite(x[: len(ids)]).all(1) & np.isfinite(y).all(1)]
    p = lib.forecast_batch(x[use], q[use])
    return use, p, np.abs(np.log1p(p) - np.log1p(y[use, None, :]))


def study(rows, *, legacy=False):
    lib = Library(rows)
    x, q, y = features(rows)
    ids = np.arange(len(y))
    ready = ids[np.isfinite(x[: len(ids)]).all(1) & np.isfinite(y).all(1)]

    periods = {}

    def split(start, end):
        if not legacy:
            indices, periods[start] = select(ready, start, end, DAYS)
            return np.array(indices)
        return ready[
            (ready + 3 >= (date(start, 1, 1) - START).days)
            & (ready + 2 + DAYS < (date(end, 1, 1) - START).days)
        ]

    def curves(ids):
        return lib.forecast_batch(x[ids], q[ids])

    calibration = split(2023, 2024)
    scores = abs(np.log1p(curves(calibration)) - np.log1p(y[calibration, None, :]))
    widths = {}
    for s in SEASONS:
        mask = [season(START + int(i + 3) * DAY) == s for i in calibration]
        part = np.sort(scores[mask], axis=0)
        if len(part) < 40:
            raise ValueError("Too few calibration issues")
        widths[s] = part[int(np.ceil(0.8 * (len(part) + 1))) - 1].round(8).tolist()
    origins, forecasts, errors = retrace(lib, x, q, y)
    runs = {}
    for start, end in [(2024, 2026), (2026, 2027)]:
        ids = split(start, end)
        p = forecasts[np.searchsorted(origins, ids)]
        seasons = np.array([season(START + int(i + 3) * DAY) for i in ids])
        fixed = np.array([widths[s] for s in seasons])
        w = np.stack(
            [adaptive(width, errors, origins, i) for width, i in zip(fixed, ids)]
        )
        run = {}
        for name in (*SEASONS, "All"):
            use = np.ones(len(ids), bool) if name == "All" else seasons == name
            run[name] = dict(
                n=int(use.sum()),
                last=str(START + int(ids[use][-1] + 2 + DAYS) * DAY),
                fixedCandidates={
                    m: stats(p[use, j], y[ids[use]], fixed[use, j])
                    for j, m in enumerate(NAMES)
                    if j >= 2
                },
                models={
                    m: stats(p[use, j], y[ids[use]], w[use, j])
                    for j, m in enumerate(NAMES)
                },
            )
        runs[start] = run
    result = dict(examples=len(lib.x), calibration=len(calibration), widths=widths, runs=runs)
    if not legacy:
        result.update(calendar="as-of-v1", periods=periods)
    return result


if __name__ == "__main__":
    report = {site: study(archive(site)) for site in SITES}
    print(json.dumps(report, indent=2))
