"""Build the Rise study display values from the saved replays and observations."""
import csv
from datetime import datetime, timedelta, timezone
import json
import numpy as np

from rises import DATA, EXAMPLE, archive
from melt import Library, SITES, features

ROOT = DATA.parent


def compare(report):
    years = list(report["years"].values())
    n = sum(y["n"] for y in years)
    summary = {}
    for model in years[0]["models"]:
        pairs = [(y, y["models"][model]) for y in years]
        high = sum(m["high_n"] for _, m in pairs)
        summary[model] = dict(
            mae=round(sum(m["mae"] * y["n"] for y, m in pairs) / n, 2),
            high_mae=round(sum((m["high_mae"] or 0) * m["high_n"] for _, m in pairs)/high, 2),
            better_years=sum(m["mae"] < y["models"]["current"]["mae"] for y, m in pairs),
            hits=sum(m["detected"] for _, m in pairs),
            false=sum(m["false_alarms"] for _, m in pairs))
    return dict(n=n, models=summary,
                upstream=sum(y["upstream_available"] for y in years),
                yesterday=sum(y["yesterday_available"] for y in years))


def external(rows):
    cycle = datetime(2024, 6, 5, tzinfo=timezone.utc)
    if [int(r["lead"]) for r in rows] != list(range(30, 150)):
        raise ValueError("Need all five days in order")
    for r in rows:
        valid = cycle + timedelta(hours=int(r["lead"]))
        created = datetime.fromisoformat(r["uploaded"])
        if (datetime.fromisoformat(r["valid_utc"]) != valid
                or not cycle <= created <= cycle + timedelta(hours=15)):
            raise ValueError("Late or misaligned cycle")
    out = {}
    for site in SITES:
        hourly = np.array([float(r[site]) for r in rows])
        if not np.isfinite(hourly).all() or hourly.min() < 0:
            raise ValueError("Invalid streamflow")
        nwm = hourly.reshape(5, 24).mean(1)
        observations = archive(site)
        x, q, y = features(observations)
        i = EXAMPLE
        tree = Library(observations).forecast_batch(x[i:i+1], q[i:i+1])[0, 2]
        out[site] = dict(nwm=nwm.round(2).tolist(), trees=tree.round(2).tolist(),
                         observed=y[i].tolist(),
                         nwm_mae=round(float(abs(nwm-y[i]).mean()), 2),
                         tree_mae=round(float(abs(tree-y[i]).mean()), 2))
    return out


def build():
    doc = json.loads((ROOT/"rises.json").read_text())
    with (ROOT/"noaa-hourly.csv").open() as f:
        cycle = external(list(csv.DictReader(f)))
    with (DATA/"morning.csv").open() as f:
        readings = list(csv.DictReader(f))
    start = datetime(2024, 6, 5, 6, tzinfo=timezone.utc)
    times = [datetime.fromisoformat(r["utc"]) for r in readings]
    if times != [start + timedelta(minutes=5*i) for i in range(109)]:
        raise ValueError("Check five-minute sequence")
    return dict(training=doc["training"], pre2010=doc["pre2010"], risk=doc["risk"],
                comparison=compare(doc), morning=[float(r["cfs"]) for r in readings],
                external=cycle)


if __name__ == "__main__":
    print(json.dumps(build(), indent=2, allow_nan=False))
