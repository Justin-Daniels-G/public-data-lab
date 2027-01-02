"""A separate prospective series. Read v1.4 snapshots and first outcomes, never edit them."""
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
import hashlib
import os
import sys

import numpy as np
import torch

from contenders import NAMES, Panel, VERSION, fingerprint
from daily import read, write
from feeds import flow_feed, readings, read_csv, DAY
from intervals import STATIONS
from melt import VERSION as RUNOFF, SITES, DAYS, features, ROOT
from regional import MT
from settlement import ERRORS, check, available


def now():
    return datetime.now(timezone.utc)


def probe(directory, today, site):
    """Record receipt time, including empty responses. Never infer a release timestamp."""
    gauge = STATIONS[site][0]
    start, end = today - 7 * DAY, today - DAY
    samples, state = {}, "ok"
    try:
        # Four serial optional requests share the job with the main forecasts.
        flow = flow_feed(end, gauge, str(start), _timeout=9, _delays=(1,))
        if not isinstance(flow, dict) or not all(
                isinstance(flow.get(key), list) for key in ('links', 'features')):
            raise ValueError("Malformed daily response")
        values, statuses = readings(flow, gauge)
        modified = {f['properties']['time']: f['properties'].get('last_modified')
                    for f in flow['features']}
        if any(not str(start) <= day <= str(end) for day in values):
            raise ValueError("Unexpected observation date")
        samples = {day: dict(flow=value, status=statuses[day], modified=modified[day])
                   for day, value in values.items() if value is not None}
    except ERRORS as exc:
        state = "unavailable"
        print(f"::warning::{site} gauge probe failed ({type(exc).__name__})")
    stamp = now()
    if stamp.astimezone(MT).date() != today:
        raise ValueError("Probe date rolled over")
    days = [str(start + i * DAY) for i in range(7)]
    event = dict(gauge=gauge, received=stamp.isoformat(), state=state,
                 observations={d: samples.get(d) for d in days})
    path = directory / 'polls' / (stamp.strftime('%Y%m%dT%H%M%S%fZ') + '.json')
    write(path, event, True)
    first = directory / 'first.json'
    seen = read(first) if first.exists() else {}
    for day, reading in samples.items():
        seen.setdefault(day, dict(**reading, received=event['received']))
    write(first, seen)
    return dict(day=str(end), checked=event['received'], state=state,
                observation=seen.get(str(end)), poll=path.name)


def validate(record, site, today, lock):
    issued = date.fromisoformat(record['issue'])
    stamp = datetime.fromisoformat(record['utc'])
    receipt = record['receipt']
    poll = datetime.fromisoformat(receipt['checked'])
    if (record['version'] != VERSION or record['fingerprint'] != lock
            or record['site'] != site or issued > today
            or not stamp.tzinfo or not poll.tzinfo or poll > stamp
            or stamp.astimezone(MT).date() != issued or poll.astimezone(MT).date() != issued
            or record['cutoff'] != str(issued - 2*DAY) or receipt['day'] != str(issued - DAY)
            or record['dates'] != [str(issued + i*DAY) for i in range(1, DAYS+1)]
            or set(record['curves']) != set(NAMES)):
        raise ValueError('Incompatible field trial issue')
    observation = receipt['observation']
    if observation is not None:
        received = datetime.fromisoformat(observation['received'])
        if (not received.tzinfo or received > poll or received.astimezone(MT).date() != issued
                or not 0 <= observation['flow'] <= 100000):
            raise ValueError('Invalid arrival time or value')
    elif record['curves']['fresh'] != record['curves']['trees']:
        raise ValueError('Missing observation must use original trees')
    for values in record['curves'].values():
        if len(values) != DAYS or not all(np.isfinite(v) and v >= 0 for v in values):
            raise ValueError('Bad curve')


def issue(source, site, today, receipt, lock):
    name = str(today)
    base = read(source / 'issues' / (name + '.json'))
    check(base, site, RUNOFF)
    path = source / 'snapshots' / (name + '.csv')
    rows = read_csv(path)
    if (base['issue'] != name or rows[-1][0] != base['cutoff']
            or hashlib.sha256(path.read_bytes()).hexdigest() != base['snapshot']):
        raise ValueError('Wrong dated snapshot')
    x, q, _ = features(rows)
    recent = receipt['observation']
    panel = Panel(site)
    pred, _ = panel.forecast(x, q, np.array([len(rows)-1]),
                             np.array([recent['flow'] if recent else np.nan]))
    curves = {k: v[0].round(3).tolist() for k, v in pred.items()}
    if curves['trees'] != base['models']['Boosted trees']['flow']:
        raise ValueError('Tree control differs from the original issue')
    record = dict(site=site, version=VERSION, issue=name, utc=now().isoformat(),
                  cutoff=base['cutoff'], receipt=receipt, dates=base['dates'],
                  snapshot=base['snapshot'], fingerprint=lock, revision=os.getenv('GITHUB_SHA'),
                  curves=curves)
    validate(record, site, today, lock)
    return record


def score(records, outcomes, today, names=NAMES):
    """Average within target day first, and separately within each lead."""
    seen = available(outcomes, today)
    grouped, leads = defaultdict(list), [[] for _ in range(DAYS)]
    pending = overdue = 0
    for record in records:
        for i, target in enumerate(record['dates']):
            if target > str(today - 2 * DAY):
                pending += 1
            elif target not in seen:
                overdue += 1
            else:
                observed = seen[target][0]
                if not np.isfinite(observed) or observed < 0:
                    raise ValueError('Invalid outcome')
                errors = [abs(record['curves'][k][i] - observed) for k in names]
                grouped[target].append(errors)
                leads[i].append(errors)

    def mae(rows):
        return dict(zip(names, np.mean(rows, axis=0).round(4).tolist())) if rows else None

    return dict(dates=len(grouped), issues=len(records), pending=pending, overdue=overdue,
                pairs=sum(map(len, leads)), freshUsed=sum(
                    r['receipt']['observation'] is not None for r in records),
                mae=mae([np.mean(v, axis=0) for v in grouped.values()]),
                leads=[dict(n=len(rows), mae=mae(rows)) for rows in leads])


def publish(folder):
    torch.set_num_threads(1)
    today = now().astimezone(MT).date()
    root = folder / 'trial' / VERSION
    lock = fingerprint()
    if lock != read(ROOT.parent / 'studies' / 'paired.json')['fingerprint']:
        raise ValueError('Replay inputs or weights changed. Review before issuing.')
    sites, missing = {}, []
    for site in SITES:
        source = folder / 'runoff' / RUNOFF / site
        location = root / site
        target = location / 'issues' / f'{today}.json'
        records = []
        for path in sorted(target.parent.glob('*.json')):
            record = read(path)
            validate(record, site, today, lock)
            if path.stem != record['issue']:
                raise ValueError('Unexpected trial filename')
            records.append(record)
        if not target.exists():
            try:
                receipt = probe(location, today, site)
                record = issue(source, site, today, receipt, lock)
                write(target, record, True)
                records.append(record)
            except ERRORS as exc:
                print(f'::warning::{site} trial withheld: {exc}')
                missing.append(site)
        outcomes = source / 'observations.json'
        sites[site] = dict(current=records[-1] if records else None,
                           start=records[0]['issue'] if records else None,
                           **score(records, read(outcomes) if outcomes.exists() else {}, today))
    write(root / 'latest.json', dict(version=VERSION, issue=str(today), sites=sites,
                                      fingerprint=lock, missing=missing))
    print('Field trial', today, 'withheld', missing)


if __name__ == '__main__':
    publish(Path(sys.argv[1]))
