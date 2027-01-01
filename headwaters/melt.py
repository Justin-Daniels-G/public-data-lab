"""Matched snow ablation experiment and lead-specific empirical intervals."""

import json
from datetime import date
import numpy as np
from feeds import DAY, START, read_csv
from regional import DAYS, history, ROOT

VERSION = "1.3"
SITES = {"poudre": "reference", "clear": "golden", "eagle": "eagle"}
STOP = (date(2022, 12, 31) - START).days
NAMES = ("Standard", "Snow-aware")
SEASONS = ("Winter", "Spring", "Summer", "Fall")


def archive(site):
    return [
        row
        for path in sorted((ROOT / SITES[site]).glob("*.csv"))
        for row in read_csv(path)
    ]


def season(target):
    return SEASONS[(target.month % 12) // 3]


def features(rows):
    x, q, y, _, _, _ = history(rows)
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


def study(rows):
    lib = Library(rows)
    x, q, y = features(rows)
    ids = np.arange(len(y))
    ready = ids[np.isfinite(x[: len(ids)]).all(1) & np.isfinite(y).all(1)]

    def split(start, end):
        return ready[
            (ready + 3 >= (date(start, 1, 1) - START).days)
            & (ready + 2 + DAYS < (date(end, 1, 1) - START).days)
        ]

    def curves(ids):
        return np.stack([lib.predict(x[i], q[i]) for i in ids])

    calibration = split(2023, 2024)
    scores = abs(np.log1p(curves(calibration)) - np.log1p(y[calibration, None, :]))
    widths = {}
    for s in SEASONS:
        mask = [season(START + int(i + 3) * DAY) == s for i in calibration]
        part = np.sort(scores[mask], axis=0)
        if len(part) < 40:
            raise ValueError("Too few calibration issues")
        widths[s] = part[int(np.ceil(0.8 * (len(part) + 1))) - 1].round(8).tolist()
    runs = {}
    for start, end in [(2024, 2026), (2026, 2027)]:
        ids = split(start, end)
        p = curves(ids)
        seasons = np.array([season(START + int(i + 3) * DAY) for i in ids])
        w = np.array([widths[s] for s in seasons])
        run = {}
        for name in (*SEASONS, "All"):
            use = np.ones(len(ids), bool) if name == "All" else seasons == name
            run[name] = dict(
                n=int(use.sum()),
                last=str(START + int(ids[use][-1] + 2 + DAYS) * DAY),
                models={
                    m: stats(p[use, j], y[ids[use]], w[use, j])
                    for j, m in enumerate(NAMES)
                },
            )
        runs[start] = run
    return dict(
        examples=len(lib.x), calibration=len(calibration), widths=widths, runs=runs
    )


if __name__ == "__main__":
    report = {site: study(archive(site)) for site in SITES}
    print(json.dumps(report, indent=2))
