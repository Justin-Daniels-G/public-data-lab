"""Fixed four-gauge comparison. Only the extra flow channel may use issue minus one."""
from hashlib import sha256

import numpy as np
from flow_log import log_flow as stable_log
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from melt import Library, STOP, ROOT, DAYS, SITES, archive, features
from frozen_fresh import load_fresh, DIRECTORY
from pooled import load, predict, WEIGHTS
from train_seeds import SEEDS

VERSION = "1.7"
SEED_PATHS = [ROOT / "seeds" / f"{seed}.json" for seed in SEEDS]
NAMES = ("persistence", "ridge", "trees", "shared", "ensemble", "blend", "fresh")


def fingerprint():
    """Lock inputs, model specification, prior-day trees and encoder weights for this series."""
    digest = sha256(b"1.7|ridge5|trees-v1.4|seeds12345|half-flow|fresh-log-delta")
    for path in [*(DIRECTORY / (s + ".b64") for s in SITES), WEIGHTS, *SEED_PATHS, *[p for folder in SITES.values()
                 for p in sorted((ROOT / folder).glob("*.csv"))]]:
        digest.update(path.read_bytes())
    return digest.hexdigest()


def augment(x, q, recent):
    log_flow = stable_log(recent)
    return np.column_stack((x, log_flow, log_flow - stable_log(q)))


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
        self.fresh = load_fresh(site)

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
