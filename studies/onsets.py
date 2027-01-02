"""Evaluate forecast timing retrospectively. Never use the issue-day mean as a feature."""
import json
from pathlib import Path

import numpy as np
import torch

from paired_replay import DAYS, Panel, SITES, dataset, fingerprint, select
from feeds import START, DAY
from forecast_calendar import GAP


HERE = Path(__file__).resolve().parent
PERIODS = ((2024, 2026), (2026, 2027))
EARLY = 3  # calendar days from issue to observed onset
COUNTS = ('hits', 'false_alarms', 'caught_dates', 'exact_dates', 'within_one_dates',
          'early_dates', 'early_within_one_dates')
ERRORS = ('peak_mae', 'peak_bias', 'peak_day_mae')


def analyze(preds, q, ids, y, threshold):
    """Score one gauge. Each prediction array has one row per selected cutoff in ids."""
    ids = np.asarray(ids)
    if (ids.ndim != 1 or not len(ids) or not np.issubdtype(ids.dtype, np.integer)
            or min(ids) < 0 or max(ids) >= len(y) or max(ids)+GAP >= len(q)
            or (np.diff(ids) <= 0).any() or not np.isfinite(threshold)):
        raise ValueError('Invalid historical sample')
    truth = y[ids]
    if truth.shape != (len(ids), DAYS) or not np.isfinite(truth).all() or not preds:
        raise ValueError('Incomplete targets or no models')

    # Audit only, after all predictions are fixed. Includes the eventual mean
    # on the issue date, which was unknown at forecast time.
    through_issue = q[ids[:, None] + np.arange(GAP + 1)]
    complete = np.isfinite(through_issue).all(1)
    eligible = complete & (through_issue < threshold).all(1)
    high = truth >= threshold
    crossing = eligible & high.any(1)
    observed_lead = high.argmax(1) + 1
    onset = ids + GAP + observed_lead

    def count_dates(mask):
        # argmax on a row with no crossing is meaningless. Mask it out first.
        return len(np.unique(onset[crossing & mask]))

    dates = [str(START + int(day)*DAY) for day in np.unique(onset[crossing])]
    results = {}
    for name, curve in preds.items():
        curve = np.asarray(curve)
        if curve.shape != truth.shape or not np.isfinite(curve).all() or (curve < 0).any():
            raise ValueError(f'Invalid forecasts for {name}')
        forecast = curve >= threshold
        alerted = forecast.any(1)
        hit = crossing & alerted
        offset = forecast.argmax(1) + 1 - observed_lead
        close = np.abs(offset) <= 1
        early = observed_lead >= EARLY
        # Include misses as well as hits in the magnitude and timing errors.
        peak = curve[crossing].max(1) - truth[crossing].max(1)
        day = curve[crossing].argmax(1) - truth[crossing].argmax(1)
        results[name] = dict(
            hits=int(hit.sum()), false_alarms=int((eligible & ~crossing & alerted).sum()),
            caught_dates=count_dates(hit), exact_dates=count_dates(hit & (offset == 0)),
            within_one_dates=count_dates(hit & close), early_dates=count_dates(hit & early),
            early_within_one_dates=count_dates(hit & early & close),
            peak_mae=float(abs(peak).mean()) if len(peak) else None,
            peak_bias=float(peak.mean()) if len(peak) else None,
            peak_day_mae=float(abs(day).mean()) if len(day) else None,
        )
    return dict(n=len(ids), threshold=float(threshold), incomplete=int((~complete).sum()),
                eligible=int(eligible.sum()), crossings=int(crossing.sum()),
                distinct=len(dates), dates=dates, models=results)


def pool(reports):
    """A crossing date on two gauges counts twice. Weight peak errors by windows."""
    rows = list(reports)
    totals = {k: sum(row[k] for row in rows)
              for k in ('n', 'incomplete', 'eligible', 'crossings', 'distinct')}
    n = totals['crossings']
    methods = rows[0]['models']
    if any(row['models'].keys() != methods.keys() for row in rows):
        raise ValueError('Different methods by gauge')
    models = {}
    for name in methods:
        stats = {k: sum(r['models'][name][k] for r in rows) for k in COUNTS}
        for k in ERRORS:
            total = sum(r['crossings'] * r['models'][name][k] for r in rows if r['crossings'])
            stats[k] = total/n if n else None
        models[name] = stats
    return dict(**totals, models=models)


def run(extra=None):
    """Optionally score aligned extra[site][year_string] curves for a separate study."""
    torch.set_num_threads(1)
    report = dict(fingerprint=fingerprint(), sites={}, pooled={})
    baseline = json.loads((HERE / 'paired.json').read_text())
    if baseline['fingerprint'] != report['fingerprint']:
        raise ValueError('Frozen inputs differ from the paired study')
    for site in SITES:
        panel = Panel(site)
        ids, x, q, y = dataset(site)
        runs = report['sites'][site] = {}
        for year, end in PERIODS:
            key = str(year)
            use, dates = select(ids, year, end, DAYS)
            idx = np.asarray(use)
            curves, _ = panel.forecast(x, q, idx, q[idx+1])
            source = baseline['sites'][site][key]
            if dates != source['calendar'] or panel.limit != source['threshold']:
                raise ValueError('Calendar or threshold changed')
            if extra is not None:
                additional = extra[site][key]
                if curves.keys() & additional.keys():
                    raise ValueError('Cannot replace a frozen method')
                curves.update(additional)
            runs[key] = analyze(curves, q, idx, y, panel.limit)
    for year, _ in PERIODS:
        report['pooled'][str(year)] = pool(r[str(year)] for r in report['sites'].values())
    for result in [report['pooled'], *report['sites'].values()]:
        for row in result.values():
            for model in row['models'].values():
                for k in ERRORS:
                    if model[k] is not None:
                        model[k] = round(model[k], 4)
    return report


if __name__ == '__main__':
    data = run()
    (HERE / 'onsets.json').write_text(json.dumps(data, indent=2, allow_nan=False) + '\n')
