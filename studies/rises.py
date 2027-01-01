"""Poudre data ablation. All inputs are historical, never used to change issued forecasts."""
from pathlib import Path
from datetime import date
import csv
import json

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits
from water_years import split, metrics, features, archive, START, DAY, GAP, DAYS
from feeds import read_csv
from melt import STOP

DATA = Path(__file__).resolve().parent / "inputs"
EXAMPLE = (date(2024, 6, 3) - START).days
TRIGGER = .20


def inputs():
    current = archive("poudre")
    x, q, y = features(current)
    extra = [r for path in sorted(DATA.glob("poudre-*.csv")) for r in read_csv(path)]
    origin = date.fromisoformat(extra[0][0])
    if len(extra) != (START-origin).days:
        raise ValueError("Noncontiguous extension")
    full, fq, fy = features(extra + current, start=origin)
    np.testing.assert_allclose(full[len(extra)+59:], x[59:], equal_nan=True)
    old = np.flatnonzero(np.isfinite(full[:len(extra)]).all(1)
                         & np.isfinite(fy[:len(extra)]).all(1))
    old = old[old + GAP + DAYS < len(extra)]
    valid = np.flatnonzero(np.isfinite(x[:len(y)]).all(1) & np.isfinite(y).all(1))
    with (DATA/"canyon.csv").open() as f:
        gauge = {r["date"]: float(r["cfs"]) for r in csv.DictReader(f)}
    up = np.array([gauge.get(r[0], np.nan) for r in current])
    fresh = np.r_[q[1:], np.nan]
    fields = {
        "current": x,
        "upstream": np.column_stack((x, np.log1p(up), np.log1p(up)-np.log1p(q))),
        "yesterday": np.column_stack((x, np.log1p(fresh), np.log1p(fresh)-np.log1p(q))),
    }
    return valid, fields, q, y, (full[old], fq[old], fy[old])


def inventory(ids, q, y, threshold):
    below = ids[q[ids] < threshold]
    hits = below[y[below].max(1) >= threshold]
    similar = hits[(q[hits] <= 115) & (y[hits].max(1) >= 987)]
    def runs(ix):
        return int(bool(len(ix))) + int((np.diff(ix) > 1).sum())
    return dict(windows=len(ids), below=len(below), crossings=len(hits),
                crossing_runs=runs(hits), similar=len(similar), similar_runs=runs(similar))


def trees(x, q, y, train, test, extra=None):
    a, b, c = x[train], q[train], y[train]
    if extra is not None:
        a, b, c = [np.concatenate([old, new]) for old, new in zip(extra, (a, b, c))]
    delta = np.log1p(c) - np.log1p(b[:, None])
    out = []
    for target in delta.T:
        model = HistGradientBoostingRegressor(
            loss="absolute_error", max_leaf_nodes=12, min_samples_leaf=40,
            learning_rate=.06, max_iter=80, l2_regularization=1,
            early_stopping=False, random_state=42)
        out.append(model.fit(a, target).predict(x[test]))
    return np.maximum(0, np.expm1(np.log1p(q[test, None]) + np.array(out).T))


def probabilities(x, q, y, train, test, threshold):
    # The question is conditional on the last D-2 reading being below threshold.
    train = train[q[train] < threshold]
    test = test[q[test] < threshold]
    def event(i):
        return y[i].max(1) >= threshold

    def predictors(i):
        return np.column_stack([x[i], q[i]/threshold])

    def month(i):
        return (START + (int(i)+GAP+1)*DAY).month

    label = event(train)
    months = np.array([month(i) for i in train])
    freq = {m: label[months == m].mean() if (months == m).any() else label.mean()
            for m in range(1, 13)}
    ref = np.array([freq[month(i)] for i in test])
    model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
    pred = model.fit(predictors(train), label).predict_proba(predictors(test))[:, 1]
    return test, event(test), ref, pred


def evaluate():
    valid, fields, q, y, extra = inputs()
    old_x, old_q, old_y = extra
    frozen = valid[valid + GAP + DAYS <= STOP]
    h = np.nanquantile(q[:STOP+1], .9)
    original = inventory(frozen, q, y, h)
    earlier = inventory(np.arange(len(old_x)), old_q, old_y, h)
    # Dates in the filtered extension need not be contiguous.
    for key in ("crossing_runs", "similar_runs"):
        del earlier[key]
    out = dict(training=original, pre2010=earlier, sample_threshold=round(h, 1), years={})
    example = {}
    risks = []
    for year in range(2017, 2027):
        train, test, boundary = split(valid, year)
        threshold = np.nanquantile(q[:boundary+1], .9)
        report = dict(n=len(test), threshold=round(float(threshold), 3), models={},
                      upstream_available=int(np.isfinite(fields["upstream"][test,-1]).sum()),
                      yesterday_available=int(np.isfinite(fields["yesterday"][test,-1]).sum()))
        # Separate detection of rises still ahead from persistence of an already-high day.
        still_low = (q[test] < threshold) & (q[test+1] < threshold)
        for name in ("current", "longer", "upstream", "yesterday"):
            x = fields.get(name, fields["current"])
            pred = trees(x, q, y, train, test, extra if name == "longer" else None)
            stats = metrics(pred, y[test], q[test], threshold)
            ahead = metrics(pred[still_low], y[test][still_low], q[test][still_low], threshold)
            stats["still_low"] = {key: ahead[key] for key in ("below_n", "crossings", "detected", "false_alarms")}
            report["models"][name] = stats
            if EXAMPLE in test:
                example[name] = np.round(pred[test == EXAMPLE][0], 2).tolist()
        ids, label, seasonal, predicted = probabilities(fields["current"], q, y, train, test, threshold)
        if EXAMPLE in ids:
            example["risk"] = round(float(predicted[ids == EXAMPLE][0]), 5)
        risks.extend(zip(ids, label, seasonal, predicted))
        out["years"][year] = report
    ids, actual, ref, prob = map(np.array, zip(*risks))
    def score(p):
        alarm = p >= TRIGGER
        return dict(brier=round(float(((p-actual)**2).mean()), 6),
                    detected=int((alarm & actual).sum()), false_alarms=int((alarm & ~actual).sum()))
    bins = []
    for a, b in [(0,.05),(.05,.10),(.10,.20),(.20,.50),(.50,1.01)]:
        mask = (prob >= a) & (prob < b)
        if mask.any():
            bins.append(dict(lower=a, n=int(mask.sum()), mean=round(float(prob[mask].mean()), 5),
                             observed=round(float(actual[mask].mean()), 5)))
    out["example"] = example
    out["risk"] = dict(n=len(ids), crossings=int(actual.sum()), trigger=TRIGGER,
                       monthly=score(ref), logistic=score(prob), reliability=bins)
    return out


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        print(json.dumps(evaluate(), indent=2, allow_nan=False))
