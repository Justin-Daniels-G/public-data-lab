"""Two independent additions to the morning trees, evaluated across water years."""
import csv
import sys

import numpy as np

from morning_years import HERE, SITES, archive, replay
from feeds import START, DAY


def index():
    # NOAA PSL meiv2.data, 12 overlapping pairs per row from Dec–Jan to Nov–Dec.
    rows = (HERE/'inputs'/'meiv2.data').read_text().splitlines()
    first, last = map(int, rows[0].split())
    values = {}
    for year, line in enumerate(rows[1:2+last-first], first):
        y, *pairs = line.split()
        if int(y) != year or len(pairs) != 12:
            raise ValueError('Invalid MEI season row')
        for month, v in enumerate(pairs, 1):
            if float(v) != -999:
                values[year, month] = float(v)
    return values


def lagged_period(issue):
    # Hold out the current month and the entire previous month.
    end = (issue.replace(day=1)-DAY).replace(day=1)-DAY
    return end.year, end.month


def departure(values, days=30):
    # Day's value minus trailing mean through that same day. The daily inputs
    # already stop at D−2. Use a neutral departure for incomplete histories.
    valid = np.isfinite(values)
    count = np.convolve(valid.astype(int), np.ones(days), 'full')[:len(values)]
    total = np.convolve(np.where(valid, values, 0), np.ones(days), 'full')[:len(values)]
    return np.where(valid & (count >= 20), values - total/np.maximum(1, count), 0)


def additions(site, q):
    mei = index()
    lagged = np.array([mei[lagged_period(START+(i+2)*DAY)] for i in range(len(q))])
    snow = np.array([r[2] for r in archive(site)], dtype=float)
    return dict(mei=lagged, local30=np.column_stack((departure(np.log1p(q)), departure(snow))))


if __name__ == '__main__':
    with (HERE/'morning-years.csv').open() as f:
        controls = {(r['site'], int(r['year'])):r for r in csv.DictReader(f)}
    fields = ['site', 'year', 'windows', 'used', 'morning', 'mei', 'local30']
    writer = csv.DictWriter(sys.stdout, fieldnames=fields, lineterminator='\n', extrasaction='ignore')
    writer.writeheader()
    for site in SITES:
        for row in replay(site, additions):
            old = controls.pop((site, row['year']))
            if row['windows'] != int(old['windows']) or abs(float(old['morning'])-row['morning']) > .0001:
                raise ValueError('Morning control drift')
            writer.writerow(row)
