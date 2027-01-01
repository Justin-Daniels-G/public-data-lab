"""Prospective, independent record of paired Transformer forecasts."""

from datetime import datetime, timezone, date
from pathlib import Path
import hashlib
import os
import sys
import numpy as np
from daily import read, write
from feeds import DAY, read_csv
from paired import VERSION, digest, restore, infer, weather_features, windows
from regional import BASINS, DAYS, MT, WX

LABELS = ("Masked", "With NWS", "Analogue + NWS", "Last flow")


def issue(net, site, record, rows, now):
    today = now.astimezone(MT).date()
    dates = [str(today + i * DAY) for i in range(1, DAYS + 1)]
    wx = record["forecast"]
    if (
        record["basin"] != site
        or record["issue"] != str(today)
        or rows[-1][0] != str(today - 2 * DAY)
        or record["cutoff"] != rows[-1][0]
        or record["dates"] != dates
        or [r[0] for r in wx["days"]] != dates
        or not datetime.fromisoformat(wx["updated"])
        <= datetime.fromisoformat(record["utc"])
        <= now
    ):
        raise ValueError("Out-of-order or mismatched regional issue")
    x = windows(rows, site)[-1:]
    t, r = np.asarray([row[1:] for row in wx["days"]]).T
    weather = weather_features(t, r)[None]
    a, b = infer(
        net, np.repeat(x, 2, axis=0), np.concatenate([np.zeros_like(weather), weather])
    )
    curves = [
        a.astype(float).round(3).tolist(),
        b.astype(float).round(3).tolist(),
        record["predictions"][WX],
        record["predictions"]["Persistence"],
    ]
    if not np.isfinite(curves).all() or np.shape(curves) != (4, DAYS):
        raise ValueError("Incomplete prediction")
    return dict(
        version=VERSION,
        sha256=digest(),
        source=record["revision"],
        site=site,
        dates=dates,
        utc=now.isoformat(timespec="seconds"),
        issue=str(today),
        snapshot=record["snapshot"],
        revision=os.getenv("GITHUB_SHA", "local"),
        predictions=dict(zip(LABELS, curves)),
    )


def score(issues, observations):
    """Matched pairs only. Trend uses complete, consecutive days at lead one."""
    errors = {}
    for item in issues:
        for lead, target in enumerate(item["dates"]):
            if target in observations:
                errors[target, lead] = np.abs(
                    np.array([item["predictions"][k][lead] for k in LABELS])
                    - observations[target][0]
                )
    summary = dict(
        pairs=len(errors), dates=len(set(d for d, i in errors)), mae={}, trend=[]
    )
    if errors:
        summary["mae"] = dict(
            zip(LABELS, np.mean(list(errors.values()), axis=0).round(3).tolist())
        )
    first = {date.fromisoformat(d): v for (d, i), v in errors.items() if i == 0}
    if first:
        days = [max(first) - i * DAY for i in reversed(range(28))]
        if all(d in first for d in days):
            for block in (days[:14], days[14:]):
                means = np.mean([first[d] for d in block], axis=0)
                summary["trend"].append(
                    dict(
                        end=str(block[-1]),
                        error=float(round(means[1], 3)),
                        baseline=float(round(means[3], 3)),
                    )
                )
    return summary


def publish(folder):
    net = restore()
    today = datetime.now(MT).date()
    root = folder / "shadow" / VERSION
    results, missing = {}, []
    for site in BASINS:
        base = folder / "regional" / site
        forecast = base / "issues" / f"{today}.json"
        output = root / site / f"{today}.json"
        if not forecast.exists():
            missing.append(site)
            print("::warning::Missing today's source for", site)
            continue
        if not output.exists():
            try:
                record = read(forecast)
                inputs = base / "inputs.csv"
                if (
                    hashlib.sha256(inputs.read_bytes()).hexdigest()
                    != record["snapshot"]
                ):
                    raise ValueError("Input hash mismatch")
                prediction = issue(
                    net, site, record, read_csv(inputs), datetime.now(timezone.utc)
                )
                if prediction["issue"] != str(today):
                    raise ValueError("Date changed during inference")
            except (ValueError, KeyError, OSError, TypeError) as exc:
                print(f"::warning::{site} candidate withheld: {exc}")
                missing.append(site)
                continue
            write(output, prediction, True)
        issues = [read(p) for p in sorted(output.parent.glob("*.json"))]
        summary = score(issues, read(base / "observations.json"))
        results[site] = dict(latest=issues[-1], runs=len(issues), **summary)
        if summary["trend"]:
            last = summary["trend"][-1]
            if last["error"] > 1.1 * last["baseline"]:
                print(
                    f"::warning::{site} weather model trails persistence by over 10% at lead one"
                )
    write(root / "latest.json", dict(version=VERSION, sites=results, missing=missing))
    print("Shadow", VERSION, "issued", sorted(results), "withheld", missing)


if __name__ == "__main__":
    publish(Path(sys.argv[1]))
