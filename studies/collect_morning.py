"""Download public USGS continuous discharge for a new, separate archive."""
import csv
from datetime import date, datetime, timedelta, timezone
import io
import math
from pathlib import Path
import sys
from urllib.parse import urlencode
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'headwaters'))
from intervals import STATIONS
from melt import SITES, START

END = date(2027, 1, 1)
HOURS = (2, 8, 14)


def fetch(site, start, end):
    params = dict(monitoring_location_id=STATIONS[site][0], parameter_code='00060',
                  statistic_id='00011', datetime=f'{start}/{end}', limit=50000,
                  properties='time,value,qualifier,unit_of_measure', f='csv')
    url = 'https://api.waterdata.usgs.gov/ogcapi/v1/collections/continuous/items?'
    req = Request(url + urlencode(params), headers={
        'User-Agent': 'Headwaters research github.com/Justin-Daniels-G/public-data-lab'})
    with urlopen(req, timeout=65) as response:
        rows = list(csv.DictReader(io.StringIO(response.read().decode())))
    if len(rows) >= params['limit']:
        middle = start + (end-start)//2
        if middle == start:
            raise ValueError('Unresolved page boundary')
        yield from fetch(site, start, middle)
        yield from fetch(site, middle, end)
        return
    for row in rows:
        if row['unit_of_measure'] != 'ft^3/s':
            raise ValueError('Unexpected discharge units')
        stamp = datetime.fromisoformat(row['time'])
        if stamp.tzinfo != timezone.utc:
            raise ValueError('Expected UTC')
        if (start <= stamp.date() < end and stamp.hour in HOURS
                and not (stamp.minute or stamp.second or stamp.microsecond)):
            yield row['time'], row['value'], row['qualifier']


def segments(site):
    step = 4 if site == 'poudre' else 12
    for year in range(START.year, END.year):
        for month in range(1, 13, step):
            a = date(year, month, 1)
            b = date(year+1, 1, 1) if month+step > 12 else date(year, month+step, 1)
            yield a, b


def compact(path, records):
    values = {}
    for stamp, raw, flag in records:
        time = datetime.fromisoformat(stamp)
        key = time.date(), time.hour
        if key in values:
            raise ValueError(f'Duplicate observation {stamp}')
        value = float(raw) if raw else math.nan
        values[key] = raw if 0 < value <= 100000 and flag in ('', 'REVISED') else ''
    with path.open('x') as f:
        out = csv.writer(f, lineterminator='\n')
        out.writerow(['utc_date', 'q02', 'q08', 'q14'])
        day = START
        while day < END:
            out.writerow([day, *(values.get((day, h), '') for h in HOURS)])
            day += timedelta(days=1)


if __name__ == '__main__':
    destination = Path(sys.argv[1])
    destination.mkdir(exist_ok=False)
    for key in SITES:
        compact(destination / f'{key}.csv',
                (r for a, b in segments(key) for r in fetch(key, a, b)))
