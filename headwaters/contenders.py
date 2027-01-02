"""Fixed four-gauge comparison. Only the extra flow channel may use issue minus one."""
from hashlib import sha256

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from melt import Library, STOP, ROOT, DAYS, SITES, archive, features
from forecast_calendar import GAP
from pooled import load, predict, WEIGHTS
from train_seeds import SEEDS

VERSION = "1.7"
SEED_PATHS = [ROOT / "seeds" / f"{seed}.json" for seed in SEEDS]
NAMES = ("persistence", "ridge", "trees", "shared", "ensemble", "blend", "fresh")


def fingerprint():
    """Lock inputs, model specification and encoder weights for this series."""
    digest = sha256(b"1.7|ridge5|trees-v1.4|seeds12345|half-flow|fresh-log-delta")
    for path in [WEIGHTS, *SEED_PATHS, *[p for folder in SITES.values()
                 for p in sorted((ROOT / folder).glob("*.csv"))]]:
        digest.update(path.read_bytes())
    return digest.hexdigest()


def augment(x, q, recent):
    log_flow = np.log1p(recent)
    return np.column_stack((x, log_flow, log_flow - np.log1p(q)))


def tree_flow(models, x, q):
    delta = np.column_stack([m.predict(x) for m in models])
    return np.maximum(0, np.expm1(np.log1p(q[:, None]) + delta))


class Panel:
    def __init__(self, site):
        self.site = site
        self.shared = load()
        self.seeds = [load(p) for p in SEED_PATHS]
        rows = archive(site)
        x, q, y = features(rows)
        self.limit = float(np.nanquantile(q[:STOP + 1], .9))
        self.library = Library(rows).fit_trees()
        self.ridge = make_pipeline(StandardScaler(), Ridge(alpha=5)).fit(
            self.library.x, self.library.change)
        # The previous day's flow is a separate covariate. Snow and other
        # meteorological observations retain the original two-day delay.
        ids = np.arange(len(y))
        train = ids[(ids + GAP + DAYS <= STOP) & np.isfinite(x[ids]).all(1)
                    & np.isfinite(y).all(1) & np.isfinite(q[ids + 1])]
        fresh = Library(rows)
        fresh.x = augment(x[train], q[train], q[train + 1])
        fresh.change = np.log1p(y[train]) - np.log1p(q[train, None])
        self.fresh = fresh.fit_trees().trees

    def forecast(self, x, q, ids, recent):
        last, a = q[ids], x[ids]
        if recent.shape != last.shape or not np.isfinite(a).all():
            raise ValueError("Invalid features or missing cutoff")
        ridge = np.maximum(0, np.expm1(np.log1p(last[:, None]) + self.ridge.predict(a)))
        trees = tree_flow(self.library.trees, a, last)
        shared = predict(self.shared, self.site, x, q, ids)
        members = np.stack([predict(net, self.site, x, q, ids) for net in self.seeds])
        ensemble = members.mean(axis=0)
        fresh = trees.copy()
        use = np.isfinite(recent)
        if use.any():
            extra = augment(a[use], last[use], recent[use])
            fresh[use] = tree_flow(self.fresh, extra, last[use])
        forecasts = dict(persistence=np.repeat(last[:, None], DAYS, axis=1),
                         ridge=ridge, trees=trees, shared=shared, ensemble=ensemble,
                         blend=(trees + ensemble) / 2, fresh=fresh)
        if not all(p.shape == (len(ids), DAYS) and np.isfinite(p).all()
                   and (p >= 0).all() for p in forecasts.values()):
            raise ValueError("Invalid five-day curve")
        return forecasts, members
