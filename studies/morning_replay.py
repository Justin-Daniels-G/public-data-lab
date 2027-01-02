"""One fixed tree specification, new timing. No tuning on the replay dates."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import torch

from paired_replay import Panel, SITES, dataset, select, intervals
from onsets import analyze, pool, PERIODS
from feeds import START, DAY
from frozen_fresh import export
from melt import DAYS, STOP, Library, archive
from morning_model import DIRECTORY, augment, fingerprint, predict
from contenders import tree_flow

HERE = Path(__file__).resolve().parent


def load_samples(path, length):
    with path.open() as f:
        rows = list(csv.DictReader(f))
    if len(rows) < length or any(row['utc_date'] != str(START+i*DAY) for i, row in enumerate(rows)):
        raise ValueError('Misaligned continuous observations')
    return np.array([[float(row[col]) if row[col] else np.nan for col in ('q02', 'q08', 'q14')]
                     for row in rows])


def train_ids(ids, samples):
    return ids[(ids + 2 + DAYS <= STOP) & np.isfinite(samples[ids+2]).all(1)]


def fit(site, ids, x, q, y, samples, output):
    # The example is indexed by its daily cutoff. Telemetry belongs to issue day.
    m = samples[ids+2]
    library = Library(archive(site))
    library.x = augment(x[ids], q[ids], m)
    library.change = np.log1p(y[ids]) - np.log1p(m[:, -1, None])
    models = library.fit_trees().trees
    export(site, models, output)
    from frozen_fresh import load_fresh
    np.testing.assert_allclose(tree_flow(models, library.x, m[:, -1]),
                               tree_flow(load_fresh(site, output), library.x, m[:, -1]),
                               rtol=0, atol=1e-8)


def summarize(preds, truth, ids):
    names = list(preds)
    errors = np.stack([abs(p-truth) for p in preds.values()], axis=1)
    overall = errors.mean(axis=2)
    delta = overall - overall[:, [names.index('morning')]]
    ci = intervals(delta, ids, 30)
    return {name:dict(mae=round(float(overall[:, j].mean()), 4),
                      leads=errors[:, j].mean(0).round(4).tolist(),
                      minusMorning=round(float(delta[:, j].mean()), 4), ci=ci[j])
            for j, name in enumerate(names)}


def evaluate(panel, ids, x, q, y, samples):
    m = samples[ids+2]
    valid = np.isfinite(m).all(1)
    use = ids[valid]
    recent = q[ids+1]
    controls, _ = panel.forecast(x, q, ids, recent)
    preds = {k:controls[k] for k in ('trees', 'fresh', 'ensemble')}
    for key in ('repeat', 'morning'):
        preds[key] = preds['fresh'].copy()
    preds['repeat'][valid] = m[valid, -1, None]
    preds['morning'][valid] = predict(panel.site, x[use], q[use], m[valid])
    # Audit strictly below-threshold starts AFTER forecasting. The issue day's
    # eventual mean cannot be known in the morning. Never feed it to the model.
    low = valid & (m < panel.limit).all(1)
    audit = analyze({k:p[low] for k,p in preds.items()}, q, ids[low], y, panel.limit)
    matched = valid & np.isfinite(recent)
    paired = {k:p[matched] for k,p in preds.items()}
    paired['yesterday'] = np.repeat(recent[matched, None], DAYS, axis=1)
    result = dict(n=len(ids), used=len(use), matched=int(matched.sum()),
                  models=summarize(preds, y[ids], ids),
                  complete=summarize(paired, y[ids[matched]], ids[matched]), audit=audit)
    if panel.site == 'poudre':
        case = np.flatnonzero([str(START+int(i+2)*DAY) == '2024-06-05' for i in ids])
        if len(case):
            j = case.item()
            result['june5'] = dict(samples=m[j].tolist(), truth=y[ids[j]].tolist(),
                                   curves={k:p[j].round(3).tolist() for k,p in preds.items()})
    return result


def run(freeze=False):
    torch.set_num_threads(1)
    reference = json.loads((HERE/'paired.json').read_text())
    report = dict(sites={}, pooled={}, inputs={})
    for site in SITES:
        path = HERE/'inputs'/'morning'/f'{site}.csv'
        ids, x, q, y = dataset(site)
        samples = load_samples(path, len(q))
        ix = train_ids(ids, samples)
        report['inputs'][site] = dict(training=len(ix), sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        if freeze:
            fit(site, ix, x, q, y, samples, DIRECTORY)
        panel = Panel(site)
        runs = report['sites'][site] = {}
        for year, end in PERIODS:
            use, _ = select(ids, year, end, DAYS)
            r = runs[str(year)] = evaluate(panel, np.array(use), x, q, y, samples)
            prior = reference['sites'][site][str(year)]
            if prior['n'] != r['n'] or any(abs(r['models'][k]['mae'] - prior['models'][k]['mae']) > .0001
                                           for k in ('trees', 'fresh', 'ensemble')):
                raise ValueError('Replay calendar or controls changed')
            print(site, year, r['n'], r['used'], {k:v['mae'] for k,v in r['models'].items()})
    for year, end in PERIODS:
        report['pooled'][str(year)] = pool(r[str(year)]['audit'] for r in report['sites'].values())
    report['fingerprint'] = fingerprint()
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--freeze', action='store_true', help='Create new weights only in a clean directory')
    data = run(parser.parse_args().freeze)
    (HERE/'morning.json').write_text(json.dumps(data, allow_nan=False, indent=2)+'\n')
