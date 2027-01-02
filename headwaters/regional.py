"""An independent, paired comparison of snowmelt analogues with and without NWS data."""

from datetime import date, datetime, timedelta, timezone
import hashlib
import re
from zoneinfo import ZoneInfo

import numpy as np

from daily import read, reconcile, write
from feeds import DAY, START, csv_text, download, get, read_csv
from freeze import load
from flow_log import log_flow
from models import ROOT, predict, reference, samples

MT = ZoneInfo("America/Denver")
BASINS = {
    "poudre": ("USGS-06752260", "551:CO:SNTL", "BOU/35,100"),
    "clear": ("USGS-06719505", "602:CO:SNTL", "BOU/31,61"),
}
DAYS = 5
ALGO = "Analogues"
WX = "NWS analogues"
METHOD = "1.1"


def weather(grid, today, now):
    """Average temperatures and integrate precipitation over five complete local days."""
    p = grid["properties"]
    stamp = datetime.fromisoformat(p["updateTime"])
    if not timedelta(0) <= now - stamp <= timedelta(hours=18):
        raise ValueError("Expired or future NWS grid")
    result = []
    for day in range(1, DAYS + 1):
        target = today + day * DAY
        a, b = (
            datetime.combine(d, datetime.min.time(), MT).astimezone(timezone.utc)
            for d in (target, target + DAY)
        )
        values = [str(target)]
        for key, unit in (
            ("temperature", "wmoUnit:degC"),
            ("quantitativePrecipitation", "wmoUnit:mm"),
        ):
            if p[key]["uom"] != unit:
                raise ValueError("Unexpected forecast units")
            segments = []
            for v in p[key]["values"]:
                start, duration = v["validTime"].split("/")
                match = re.fullmatch(
                    r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?)?", duration
                )
                if not match:
                    raise ValueError("Unexpected NWS interval")
                days, hours, minutes = [int(x or 0) for x in match.groups()]
                left = datetime.fromisoformat(start)
                right = left + timedelta(days=days, hours=hours, minutes=minutes)
                if left < b and right > a and v["value"] is not None:
                    segments.append(
                        (max(left, a), min(right, b), right - left, float(v["value"]))
                    )
            cursor, total = a, 0
            for left, right, span, value in sorted(segments):
                if left != cursor or not np.isfinite(value):
                    raise ValueError("Incomplete or overlapping forecast")
                total += value * (
                    (right - left) / (span if key != "temperature" else (b - a))
                )
                cursor = right
            if cursor != b:
                raise ValueError("Missing forecast hours")
            values.append(
                round(total * 1.8 + 32 if key == "temperature" else total / 25.4, 3)
            )
        if not -100 <= values[1] <= 140 or not 0 <= values[2] < 30:
            raise ValueError("Weather out of bounds")
        result.append(values)
    return {"updated": p["updateTime"], "days": result}


def matrix(rows, *, start=START):
    """Trailing features only. Missing inputs and labels invalidate the respective window."""
    q, snow, temp, precip = np.array([r[1:5] for r in rows], dtype=float).T
    rain = np.maximum(0, np.diff(precip, prepend=precip[0]))
    for i, r in enumerate(rows):
        if r[0] != str(start + DAY * i):
            raise ValueError("Calendar discontinuity")
        if r[0].endswith("10-01"):
            rain[i] = precip[i]
    phase = (np.arange(len(rows)) + (start - START).days) * 2 * np.pi / 365.2425
    logq = log_flow(q)

    def mean(v, n):
        return np.convolve(v, np.ones(n) / n, "full")[: len(v)]

    x = np.column_stack(
        [
            5 * np.sin(phase),
            5 * np.cos(phase),
            logq * 1.7,
            (logq - mean(logq, 4)) * 2,
            (logq - mean(logq, 10)),
            snow / 12,
            (snow - mean(snow, 7)) / 2,
            mean(temp, 4) / 14,
            mean(np.maximum(temp - 32, 0), 7) / 10,
            mean(rain, 4) / 0.22,
        ]
    )
    x[:9] = np.nan
    return x, q, temp, rain


def history(rows, *, start=START):
    x, q, temp, rain = matrix(rows, start=start)

    # D-2 is the last observed day. Targets begin at D+1.
    def ahead(a):
        return np.lib.stride_tricks.sliding_window_view(a[3:], DAYS)

    y, t, r = map(ahead, (q, temp, rain))
    valid = np.isfinite(x[: len(y)]).all(1) & np.isfinite(y + t + r).all(1)
    return x, q, y, t, r, valid


def estimate(data, train_end, at, future=None):
    x, q, y, t, r, valid = data
    # Training targets must end on or before train_end and before any evaluation targets.
    if train_end > at or not np.isfinite(x[at]).all():
        raise ValueError("Invalid cutoff or incomplete inputs")
    ids = np.flatnonzero(valid & (np.arange(len(y)) + DAYS + 2 <= train_end))
    if len(ids) < 400:
        raise ValueError("Insufficient reference history")
    dist = ((x[ids] - x[at]) ** 2).sum(1)
    changes = np.log1p(y[ids]) - np.log1p(q[ids, None])
    if future is not None:
        # Match historical outcomes to the forecast available at issue. Never use realized future inputs.
        w = np.asarray([row[1:] for row in future["days"]])
        dist += ((t[ids] - w[:, 0]) / 12) ** 2 @ np.full(DAYS, 1 / DAYS)
        dist += ((np.sqrt(r[ids]) - np.sqrt(w[:, 1])) ** 2).mean(1) / 0.14
    nearest = np.argpartition(dist, 39)[:40]
    local = np.median(changes[nearest], axis=0)
    return np.maximum(0, np.expm1(np.log1p(q[at]) + local))


def backtest(rows, basin, year):
    data = history(rows)
    x, q, y, _, _, valid = data
    start = (date(year, 1, 1) - START).days
    end = (
        (date(2027, 1, 1) - START).days
        if year == 2026
        else (date(2026, 1, 1) - START).days
    )
    stop = (date(2022, 12, 31) - START).days
    points = np.arange(len(y))
    eligible = np.isfinite(x[: len(y)]).all(1) & np.isfinite(y).all(1)
    ids = points[eligible & (points + 3 >= start) & (points + 2 + DAYS < end)]
    outputs = {
        "Persistence": np.repeat(q[ids, None], DAYS, axis=1),
        ALGO: np.stack([estimate(data, stop, i) for i in ids]),
    }
    if basin == "poudre":
        windows, _ = samples(rows)
        _, ridge, net = predict(load()[0], windows[ids - 55])
        outputs.update(Ridge=ridge[:, :DAYS], Transformer=net[:, :DAYS])
    return dict(
        first=rows[ids[0] + 3][0],
        last=rows[ids[-1] + 2 + DAYS][0],
        origins=len(ids),
        mae={k: round(float(abs(v - y[ids]).mean()), 3) for k, v in outputs.items()},
    )


def report():
    import json

    clear = [
        row for p in sorted((ROOT / "golden").glob("*.csv")) for row in read_csv(p)
    ]
    result = {
        k: {str(year): backtest(rows, k, year) for year in [2024, 2026]}
        for k, rows in [("poudre", reference()), ("clear", clear)]
    }
    print(json.dumps(result, indent=2))


def issue(basin, today, rows, weather_grid, now):
    gauge, station, grid = BASINS[basin]
    if rows[-1][0] != str(today - 2 * DAY):
        raise ValueError("Stale regional inputs")
    if not weather_grid["properties"]["@id"].endswith("/" + grid):
        raise ValueError("Wrong NWS grid")
    wx = weather(weather_grid, today, now)
    data = history(rows)
    i = len(rows) - 1
    base, adjusted = (estimate(data, i, i, weather) for weather in (None, wx))
    return dict(
        issue=str(today),
        version=METHOD,
        basin=basin,
        gauge=gauge,
        station=station,
        cutoff=rows[-1][0],
        grid=grid,
        forecast=wx,
        dates=[v[0] for v in wx["days"]],
        utc=now.isoformat(timespec="seconds"),
        bounds={},
        snapshot=hashlib.sha256(csv_text(rows).encode()).hexdigest(),
        readings=[rows[-1][1], rows[-1][2], rows[-1][3]],
        predictions={
            ALGO: base.round(3).tolist(),
            WX: adjusted.round(3).tolist(),
            "Persistence": [rows[-1][1]] * DAYS,
        },
    )


def refresh(folder):
    import os

    today = datetime.now(MT).date()
    view, errors = {}, []
    for key, (gauge, station, grid) in BASINS.items():
        base = folder / key
        latest = base / "latest.json"
        path = base / "issues" / f"{today}.json"
        if not path.exists():
            try:
                if key == "poudre" and (folder.parent / "inputs.csv").exists():
                    rows = read_csv(folder.parent / "inputs.csv")
                else:
                    rows = download(today - 2 * DAY, gauge, station)
                nws = get("https://api.weather.gov/gridpoints/" + grid)
                current = issue(key, today, rows, nws, datetime.now(timezone.utc))
                if datetime.now(MT).date() != today:
                    raise ValueError("Issue date changed")
                current["revision"] = os.getenv("GITHUB_SHA", "local")
                previous = [read(p) for p in sorted((base / "issues").glob("*.json"))]
                observations = base / "observations.json"
                first = read(observations) if observations.exists() else {}
                scores, revised = reconcile(
                    previous + [current],
                    {r[0]: (r[1], r[5]) for r in rows if r[1] is not None},
                    first,
                )
                for score in scores:
                    score["leads"] = score["leads"][:DAYS]
                write(path, current, True)
                write(observations, first)
                write(
                    latest,
                    dict(
                        current=current,
                        scores=scores,
                        revised=revised,
                        settled=len(first),
                        runs=len(previous) + 1,
                    ),
                )
                (base / "inputs.csv").write_text(csv_text(rows))
                print(key, today, "first observed outcomes", len(first))
            except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
                print(f"::warning::{key} forecast withheld: {exc}")
                errors.append(key)
        if latest.exists():
            view[key] = read(latest)
    write(folder / "latest.json", dict(basins=view, withheld=errors))
    if errors:
        print("Unavailable:", errors)


if __name__ == "__main__":
    import sys
    from pathlib import Path

    if len(sys.argv) == 1:
        report()
    else:
        refresh(Path(sys.argv[1]))
