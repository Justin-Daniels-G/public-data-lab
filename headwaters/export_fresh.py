"""Offline training for a clean release directory. Never run during issuance."""
import numpy as np
from contenders import augment
from forecast_calendar import GAP
from frozen_fresh import export, load_fresh
from melt import Library, STOP, DAYS, SITES, archive, features

if __name__ == '__main__':
    for site in SITES:
        rows = archive(site)
        x, q, y = features(rows)
        # The previous day's flow is a separate covariate. Snow and other
        # meteorological observations retain the original two-day delay.
        ids = np.arange(len(y))
        train = ids[(ids + GAP + DAYS <= STOP) & np.isfinite(x[ids]).all(1)
                    & np.isfinite(y).all(1) & np.isfinite(q[ids + 1])]
        fresh = Library(rows)
        fresh.x = augment(x[train], q[train], q[train + 1])
        fresh.change = np.log1p(y[train]) - np.log1p(q[train, None])
        models = fresh.fit_trees().trees
        export(site, models)
        for original, saved in zip(models, load_fresh(site)):
            np.testing.assert_array_equal(original.predict(fresh.x), saved.predict(fresh.x))
        print(site, 'verified', len(train))
