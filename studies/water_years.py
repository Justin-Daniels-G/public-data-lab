"""Rolling water-year replay of a fixed 50/50 candidate, entirely offline."""
import csv
import sys
from datetime import date
from pathlib import Path

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "headwaters"))
from melt import SITES, archive, features, START, DAYS
from forecast_calendar import GAP
from feeds import DAY


def split(valid, year):
    # Refit on September 30 labels and wait for them before simulating an issue.
    boundary = (date(year - 1, 9, 30) - START).days
    stop = (date(year, 9, 30) - START).days
    end = valid + GAP + DAYS
    train = valid[end <= boundary]
    test = valid[(valid >= boundary) & (end <= stop)]
    if not len(test) or not len(train) or train[-1] + GAP + DAYS > test[0]:
        raise ValueError("Invalid split")
    return train, test, boundary


def predict(x, q, y, train, test):
    def flows(changes):
        return np.maximum(0, np.expm1(np.log1p(q[test, None]) + changes))

    change = np.log1p(y[train]) - np.log1p(q[train, None])
    linear = make_pipeline(StandardScaler(), Ridge(alpha=5)).fit(x[train], change)
    ridge = flows(linear.predict(x[test]))
    tree_changes = []
    for lead in change.T:
        model = HistGradientBoostingRegressor(
            loss="absolute_error", max_leaf_nodes=12, min_samples_leaf=40,
            learning_rate=.06, max_iter=80, l2_regularization=1,
            early_stopping=False, random_state=42)
        tree_changes.append(model.fit(x[train], lead).predict(x[test]))
    trees = flows(np.array(tree_changes).T)
    return dict(persistence=np.broadcast_to(q[test, None], trees.shape),
                ridge=ridge, trees=trees, blend=(trees + ridge) / 2)


def metrics(pred, truth, last, threshold):
    if pred.shape != truth.shape or not np.isfinite(pred).all():
        raise ValueError("Invalid prediction series")
    high = truth.max(axis=1) >= threshold
    alarm = pred.max(axis=1) >= threshold
    below = last < threshold
    loss = np.abs(pred - truth).mean(axis=1)

    def mean(values):
        return round(float(values.mean()), 5) if len(values) else None

    return dict(mae=mean(loss), high_n=int(high.sum()), high_mae=mean(loss[high]),
                other_mae=mean(loss[~high]),
                peak_bias=mean(pred[high].max(axis=1) - truth[high].max(axis=1)),
                peak_day_error=mean(abs(pred[high].argmax(axis=1) - truth[high].argmax(axis=1))),
                below_n=int(below.sum()), crossings=int((high & below).sum()),
                detected=int((high & alarm & below).sum()),
                false_alarms=int((~high & alarm & below).sum()))


def rows():
    for site in SITES:
        x, q, y = features(archive(site))
        valid = np.flatnonzero(np.isfinite(x[:len(y)]).all(1) & np.isfinite(y).all(1))
        for year in range(2017, 2027):
            train, test, boundary = split(valid, year)
            threshold = np.nanquantile(q[:boundary+1], .9)
            for model, pred in predict(x, q, y, train, test).items():
                yield dict(site=site, year=year, model=model, windows=len(test),
                           train_last=START + int(train[-1] + GAP + DAYS) * DAY,
                           first_cutoff=START + int(test[0]) * DAY,
                           threshold=round(float(threshold), 3),
                           **metrics(pred, y[test], q[test], threshold))


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        writer = None
        for row in rows():
            if writer is None:
                writer = csv.DictWriter(sys.stdout, fieldnames=list(row), lineterminator="\n")
                writer.writeheader()
            writer.writerow(row)
