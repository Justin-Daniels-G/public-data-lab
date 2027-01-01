"""Publish paired five-day intervals separately from weather and neural experiments."""

import hashlib
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
import numpy as np

from melt import adaptive, retrace
from daily import read, write
from feeds import csv_text, download, DAY, read_csv
from melt import VERSION, SITES, NAMES, Library, archive, features, bounds, season
from regional import ROOT, MT, DAYS, BASINS
from feeds import flow_feed, readings
from settlement import SCHEMA, ERRORS, archive_rows, available, check, overdue, preserve_inputs


def score(issues, rows, seen):
    actual = {r[0]: [r[1], r[5]] for r in rows if r[1] is not None}
    scores = {k: [] for k in NAMES}
    for issue in issues:
        for i, target in enumerate(issue["dates"]):
            if target not in seen:
                if target not in actual:
                    continue
                seen[target] = actual[target]
            value = seen[target][0]
            for model in NAMES:
                p = issue["models"][model]
                low, high = p["lower"][i], p["upper"][i]
                scores[model].append(
                    [
                        abs(value - p["flow"][i]),
                        float(low <= value <= high),
                        high - low + 10 * max(low - value, value - high, 0),
                    ]
                )
    result = {}
    for name, points in scores.items():
        if points:
            result[name] = dict(
                zip(
                    ["mae", "coverage", "intervalScore"],
                    np.mean(points, axis=0).round(4).tolist(),
                )
            )
    return dict(dates=len(seen), pairs=len(scores[NAMES[0]]), scores=result)


def forecast(site, rows, now):
    today = now.astimezone(MT).date()
    if rows[-1][0] != str(today - 2 * DAY):
        raise ValueError("Incorrect observation cutoff")
    dates = [str(today + DAY * d) for d in range(1, DAYS + 1)]
    x, q, y = features(rows)
    lib = Library(archive(site))
    pred = lib.forecast_batch(x[-1:], q[-1:])[0]
    s = season(today + DAY)
    widths = np.array(read(ROOT / "runoff.json")[site]["widths"][s])
    origins, _, errors = retrace(lib, x, q, y)
    widths = adaptive(widths, errors, origins, len(rows) - 1)
    lo, hi = bounds(pred, widths)
    if not (np.isfinite(hi).all() and (lo <= pred).all() and (pred <= hi).all()):
        raise ValueError("Invalid interval")
    models = {
        m: dict(
            flow=pred[j].round(3).tolist(),
            lower=lo[j].round(3).tolist(),
            upper=hi[j].round(3).tolist(),
        )
        for j, m in enumerate(NAMES)
    }
    return dict(
        site=site,
        version=VERSION, schema=SCHEMA,
        issue=str(today),
        dates=dates,
        season=s,
        utc=now.isoformat(timespec="seconds"),
        cutoff=rows[-1][0],
        snapshot=hashlib.sha256(csv_text(rows).encode()).hexdigest(),
        revision=os.getenv("GITHUB_SHA", "local"),
        models=models,
        recent=[[r[0], r[1], r[2], r[3]] for r in rows[-14:]],
    )


STATIONS = {**{k: v[:2] for k, v in BASINS.items()},
            "eagle": ("USGS-09070000", "842:CO:SNTL"),
            "roaring": ("USGS-09085000", "737:CO:SNTL")}


def settle(site, records, today, seen, rows):
    """Use the gauge directly when snow or regional weather inputs are unavailable."""
    cutoff = today - 2 * DAY
    due = overdue(records, seen, today)
    if due:
        actual = {r[0]: [r[1], r[5]] for r in rows if r[1] is not None}
        if not rows or rows[-1][0] != str(cutoff):
            gauge = STATIONS[site][0]
            try:
                river, status = readings(flow_feed(cutoff, gauge, due[0]), gauge)
                actual = {k: [v, status[k]] for k, v in river.items() if v is not None}
            except ERRORS as exc:
                print(f"::warning::{site} observations delayed: {exc}")
                actual = {}
        for day in due:
            if day in actual and np.isfinite(actual[day][0]) and actual[day][0] >= 0:
                seen.setdefault(day, actual[day])


def refresh(folder):
    root = folder / "runoff" / VERSION
    today = datetime.now(MT).date()
    results, missing = {}, []
    for site in SITES:
        base = root / site
        path = base / "issues" / f"{today}.json"
        obs = base / "observations.json"
        records = archive_rows(path.parent, site, today, VERSION)
        seen = read(obs) if obs.exists() else {}
        rows = []
        if not path.exists():
            try:
                if site in BASINS:
                    rows = read_csv(folder / "regional" / site / "inputs.csv")
                else:
                    rows = download(today - 2 * DAY, *STATIONS[site])
            except ERRORS as exc:
                print(f"::warning::{site} inputs unavailable: {exc}")
        # Persist first readings before a new model fit can fail.
        settle(site, records, today, seen, rows)
        write(obs, seen)
        if not path.exists():
            try:
                if not rows:
                    raise ValueError("Missing current station inputs")
                pred = forecast(site, rows, datetime.now(timezone.utc))
                if pred["issue"] != str(today):
                    raise ValueError("Issue date rolled over")
                check(pred, site, VERSION)
                preserve_inputs(base, rows, pred)
                if site not in BASINS:
                    (base / "inputs.csv").write_text(csv_text(rows))
                write(path, pred, True)
                records.append(pred)
            except ERRORS as exc:
                missing.append(site)
                print(f"::warning::{site} issue withheld: {exc}")
        if records:
            stats = score(records, [], available(seen, today))
            results[site] = dict(current=records[-1], **stats)
            write(base / "latest.json", results[site])
    write(root / "latest.json", dict(version=VERSION, sites=results, missing=missing))
    print("Interval issues", today, sorted(results), "withheld", missing)


if __name__ == "__main__":
    refresh(Path(sys.argv[1]))
