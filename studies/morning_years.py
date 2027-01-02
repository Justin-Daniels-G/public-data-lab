"""Sensitivity check using the existing ten rolling water-year splits, with yearly refits."""
import csv
import sys

import numpy as np

from morning_replay import HERE, load_samples
from contenders import augment as daily_features, tree_flow
from melt import Library, SITES, DAYS, archive
from morning_model import augment
from pooled import dataset
from water_years import split


def replay(site, extra=None):
    ids, x, q, y = dataset(site)
    samples = load_samples(HERE/'inputs'/'morning'/f'{site}.csv', len(q))
    lib = Library(archive(site))
    extra = {} if extra is None else extra(site, q)
    for year in range(2017, 2027):
        train, test, boundary = split(ids, year)

        def forecast(fit, use, transform, anchor):
            if len(fit) < 400 or fit[-1]+DAYS+2 > boundary or boundary > use[0]:
                raise ValueError('Insufficient history or overlapping training dates')
            lib.x = transform(fit)
            lib.change = np.log1p(y[fit])-np.log1p(anchor(fit)[:, None])
            models = lib.fit_trees().trees
            return tree_flow(models, transform(use), anchor(use))

        def daily(i):
            return daily_features(x[i], q[i], q[i+1])

        def morning(i):
            return augment(x[i], q[i], samples[i+2])

        trees = forecast(train, test, lambda i: x[i], lambda i: q[i])
        fresh = trees.copy()
        available = np.isfinite(q[test+1])
        fresh[available] = forecast(train[np.isfinite(q[train+1])], test[available], daily, lambda i: q[i])
        repeat, model = fresh.copy(), fresh.copy()
        valid = np.isfinite(samples[test+2]).all(1)
        repeat[valid] = samples[test[valid]+2, -1, None]
        model[valid] = forecast(train[np.isfinite(samples[train+2]).all(1)], test[valid], morning,
                                lambda i: samples[i+2, -1])
        curves = dict(trees=trees, fresh=fresh, repeat=repeat, morning=model)
        for name, columns in extra.items():
            curve = fresh.copy()
            curve[valid] = forecast(train[np.isfinite(samples[train+2]).all(1)], test[valid],
                                    lambda i: np.column_stack((morning(i), columns[i])),
                                    lambda i: samples[i+2, -1])
            curves[name] = curve
        yield dict(site=site, year=year, windows=len(test), used=int(valid.sum()),
                   **{k:round(float(abs(pred-y[test]).mean()), 5) for k,pred in curves.items()})


if __name__ == '__main__':
    writer = None
    for site in SITES:
        for row in replay(site):
            if writer is None:
                writer = csv.DictWriter(sys.stdout, fieldnames=list(row), lineterminator='\n')
                writer.writeheader()
            writer.writerow(row)
