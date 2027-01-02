"""Publish the primary forecast and eight comparisons against the same five targets."""
from datetime import date, datetime, time, timezone
import hashlib
import os
from pathlib import Path
import sys

import numpy as np

import field_trial as trial
import morning_model
from daily import read, write
from feeds import get, read_csv
from intervals import STATIONS
from melt import DAYS, ROOT, SITES, VERSION as RUNOFF, features
from regional import MT
from settlement import ERRORS

VERSION = '1.0'
NAMES = ('morning', 'repeat', *trial.NAMES)
HOURS = ('02', '08', '14')
URL = 'https://api.waterdata.usgs.gov/ogcapi/v1/collections/continuous/items'


def now():
    return datetime.now(timezone.utc)


def check_clock(stamp, day):
    if (not stamp.tzinfo or stamp.astimezone(MT).date() != day
            or stamp < datetime.combine(day, time(14), timezone.utc)):
        raise ValueError('Outside the morning issue window')


def extract(data, gauge, day, samples):
    """Check series identity throughout. Use only the three exact UTC samples."""
    if (not isinstance(data, dict) or not isinstance(data['links'], list)
            or not isinstance(data['features'], list)
            or any(link['rel'] == 'next' for link in data['links'])
            or data.get('numberReturned', len(data['features'])) != len(data['features'])):
        raise ValueError('Incomplete continuous response')
    seen = set()
    for feature in data['features']:
        p = feature['properties']
        if (p['monitoring_location_id'], p['parameter_code'], p['statistic_id'],
                p['unit_of_measure']) != (gauge, '00060', '00011', 'ft^3/s'):
            raise ValueError('Wrong continuous series')
        stamp = datetime.fromisoformat(p['time'])
        if not stamp.tzinfo or stamp in seen:
            raise ValueError('Invalid or duplicate time')
        seen.add(stamp)
        utc = stamp.astimezone(timezone.utc)
        if utc.date() != day or not time(2) <= utc.time() <= time(14):
            raise ValueError('Out-of-window reading')
        hour = utc.strftime('%H')
        if hour not in HOURS or utc.time() != time(utc.hour):
            continue
        if p['value'] is None:
            continue
        value = float(p['value'])
        if (isinstance(p['value'], bool) or not 0 < value <= 100000
                or p['qualifier'] not in (None, [], ['REVISED'])):
            raise ValueError('Rejected continuous reading')
        samples[hour] = dict(time=p['time'], flow=value, status=p.get('approval_status'),
                             qualifier=p['qualifier'], modified=p.get('last_modified'))


def probe(site, day):
    check_clock(now(), day)
    gauge = STATIONS[site][0]
    samples = dict.fromkeys(HOURS)
    try:
        data = get(URL, monitoring_location_id=gauge, parameter_code='00060',
                   statistic_id='00011', datetime=f'{day}T02:00:00Z/{day}T14:00:00Z',
                   limit=500, f='json', _timeout=9, _delays=(1,))
    except ERRORS:
        state = 'unavailable'
    else:
        try:
            extract(data, gauge, day, samples)
            state = 'ok' if all(samples.values()) else 'missing'
        except ERRORS + (OverflowError,):
            state = 'rejected'
    checked = now()
    check_clock(checked, day)
    values = [samples[h]['flow'] for h in HOURS] if state == 'ok' else None
    return dict(gauge=gauge, checked=checked.isoformat(), state=state,
                observation=values, samples=samples)


def validate(record, base, lock):
    day = date.fromisoformat(base['issue'])
    stamp = datetime.fromisoformat(record['utc'])
    receipt = record['receipt']
    checked = datetime.fromisoformat(receipt['checked'])
    check_clock(checked, day)
    check_clock(stamp, day)
    curves = record['curves']
    if (record['version'] != VERSION or record['fingerprint'] != lock
            or record['trialFingerprint'] != base['fingerprint']
            or any(record[k] != base[k] for k in ('site', 'issue', 'cutoff', 'dates', 'snapshot'))
            or receipt['gauge'] != STATIONS[base['site']][0]
            or not datetime.fromisoformat(base['utc']) <= checked <= stamp
            or set(curves) != set(NAMES)
            or record['primary'] != 'morning' or record['dailyReceipt'] != base['receipt']
            or any(curves[k] != base['curves'][k] for k in trial.NAMES)
            or any(len(v) != DAYS or not all(np.isfinite(x) and x >= 0 for x in v)
                   for v in curves.values())):
        raise ValueError('Incompatible morning issue')
    values = receipt['observation']
    if receipt['state'] == 'ok':
        for i, h in enumerate(HOURS):
            sample = receipt['samples'][h]
            if (datetime.fromisoformat(sample['time']) != datetime.combine(
                    day, time(int(h)), timezone.utc)
                    or sample['qualifier'] not in (None, [], ['REVISED'])
                    or not 0 < sample['flow'] <= 100000 or sample['flow'] != values[i]):
                raise ValueError('Invalid morning evidence')
        if len(values) != 3 or curves['repeat'] != [values[-1]] * DAYS:
            raise ValueError('Invalid last-reading comparison')
    elif (receipt['state'] not in ('missing', 'rejected', 'unavailable') or values is not None
          or any(curves[k] != curves['fresh'] for k in ('morning', 'repeat'))):
        raise ValueError('Invalid morning fallback')


def issue(source, base, day, lock):
    site = base['site']
    path = source / 'snapshots' / f'{day}.csv'
    if hashlib.sha256(path.read_bytes()).hexdigest() != base['snapshot']:
        raise ValueError('Snapshot does not match trial')
    rows = read_csv(path)
    if rows[-1][0] != base['cutoff']:
        raise ValueError('Unexpected cutoff')
    receipt = probe(site, day)
    values = receipt['observation']
    curves = dict(base['curves'])
    if values is None:
        curves['morning'] = curves['repeat'] = curves['fresh']
    else:
        x, q, _ = features(rows)
        pred = morning_model.predict(site, x[-1:], q[-1:], np.array([values]))
        curves['morning'] = pred[0].round(3).tolist()
        curves['repeat'] = [values[-1]] * DAYS
    record = dict(site=site, version=VERSION, issue=str(day), utc=now().isoformat(),
                  primary='morning', dailyReceipt=base['receipt'],
                  cutoff=base['cutoff'], receipt=receipt, dates=base['dates'],
                  snapshot=base['snapshot'], fingerprint=lock, trialFingerprint=base['fingerprint'],
                  revision=os.getenv('GITHUB_SHA'), curves=curves)
    validate(record, base, lock)
    return record


def publish(folder):
    today = now().astimezone(MT).date()
    check_clock(now(), today)
    root = folder / 'morning' / VERSION
    lock, trial_lock = morning_model.fingerprint(), trial.fingerprint()
    studies = ROOT.parent / 'studies'
    if (lock != read(studies / 'morning.json')['fingerprint']
            or trial_lock != read(studies / 'paired.json')['fingerprint']):
        raise ValueError('Frozen inputs changed. Review before issuing.')
    sites, missing = {}, []
    for site in SITES:
        source = folder / 'runoff' / RUNOFF / site
        controls = folder / 'trial' / trial.VERSION / site / 'issues'
        target = root / site / 'issues' / f'{today}.json'
        records = []
        for path in sorted(target.parent.glob('*.json')):
            base = read(controls / path.name)
            trial.validate(base, site, today, trial_lock)
            if path.stem != base['issue']:
                raise ValueError('Unexpected morning filename')
            record = read(path)
            validate(record, base, lock)
            records.append(record)
        if not target.exists():
            try:
                base = read(controls / target.name)
                trial.validate(base, site, today, trial_lock)
                if base['issue'] != str(today) or datetime.fromisoformat(base['utc']) > now():
                    raise ValueError('No current trial issue')
                record = issue(source, base, today, lock)
                write(target, record, True)
                records.append(record)
            except ERRORS as exc:
                print(f'::warning::{site} morning issue withheld: {exc}')
                missing.append(site)
        path = source / 'observations.json'
        stats = trial.score(records, read(path) if path.exists() else {}, today, names=NAMES)
        stats['morningUsed'] = stats.pop('freshUsed')
        stats['priorUsed'] = sum(r['dailyReceipt']['observation'] is not None for r in records)
        sites[site] = dict(current=records[-1] if records else None,
                           start=records[0]['issue'] if records else None, **stats)
    check_clock(now(), today)
    write(root / 'latest.json', dict(version=VERSION, issue=str(today), sites=sites,
                                      fingerprint=lock, missing=missing))
    print('Five-day forecast', today, 'withheld', missing)


if __name__ == '__main__':
    publish(Path(sys.argv[1]))
