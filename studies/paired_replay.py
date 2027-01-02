"""Compare fixed models on the corrected calendar with paired time-block resampling."""
from pathlib import Path
import json
import sys

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "headwaters"))
from contenders import Panel, fingerprint
from daily import read
from forecast_calendar import select
from melt import SITES, DAYS
from pooled import dataset
from water_years import metrics


def intervals(errors, ids, length):
    # Each draw samples entire calendar blocks, reusing indices across models.
    # Retain missing dates as gaps and weight each valid window equally.
    blocks = (ids - ids[0]) // length
    groups = np.unique(blocks)
    totals = np.stack([errors[blocks == b].sum(axis=0) for b in groups])
    sizes = np.array([(blocks == b).sum() for b in groups])
    draw = np.random.default_rng(1701).integers(len(groups), size=(4000, len(groups)))
    samples = totals[draw].sum(axis=1) / sizes[draw].sum(axis=1)[:, None]
    return np.quantile(samples, [.025, .975], axis=0).T.round(3).tolist()


def analyze(panel, ids, x, q, y):
    recent = q[ids+1]
    truth = y[ids]
    preds, members = panel.forecast(x, q, ids, recent)
    errors = np.stack([abs(p-truth).mean(1) for p in preds.values()], axis=1)
    diff = errors - errors[:, [list(preds).index('trees')]]
    cis = {days: intervals(diff, ids, days) for days in (15, 30, 60)}
    models = {}
    for j, (name, pred) in enumerate(preds.items()):
        result = metrics(pred, truth, q[ids], panel.limit)
        result.update(leads=abs(pred-truth).mean(0).round(3).tolist(),
                      minusTrees=round(float(diff[:, j].mean()), 4),
                      ci={str(k): v[j] for k, v in cis.items()})
        models[name] = result
    # Compare the reviewer's single-encoder blend separately from the five-seed blend.
    single = metrics((preds['shared']+preds['trees'])/2, truth, q[ids], panel.limit)
    return dict(n=len(ids), threshold=panel.limit, freshAvailable=int(np.isfinite(recent).sum()),
                seedMAE=abs(members-truth).mean((1, 2)).round(4).tolist(),
                singleBlend=single, models=models)


def run():
    torch.set_num_threads(1)
    report = dict(fingerprint=fingerprint(), sites={})
    calendar = read(HERE/'calendar.json')['five']
    for site in SITES:
        panel = Panel(site)
        ids, x, q, y = dataset(site)
        runs = report['sites'][site] = {}
        for year, end in [(2024, 2026), (2026, 2027)]:
            use, dates = select(ids, year, end, DAYS)
            r = analyze(panel, np.asarray(use), x, q, y)
            expected = calendar[site]['runs'][str(year)]
            if r['n'] != expected['n'] or abs(r['models']['trees']['mae'] -
                    expected['models']['Boosted trees']['mae']) > .0001:
                raise ValueError('Corrected calendar or tree replay changed')
            runs[str(year)] = dict(**r, calendar=dates)
            print(site, year, r['n'], r['freshAvailable'],
                  {k:(v['mae'], v['detected'], v['false_alarms']) for k,v in r['models'].items()})
    return report


if __name__ == '__main__':
    (HERE/'paired.json').write_text(json.dumps(run(), indent=2, allow_nan=False)+'\n')
