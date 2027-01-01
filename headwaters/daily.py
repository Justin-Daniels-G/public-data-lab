"""Publish one dated forecast, reconcile earlier issues and build a small public view."""
import hashlib
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import torch

from feeds import DAY, START, csv_text, download
from freeze import load
from models import GAP, H, NAMES, ROOT, VERSION, fit, interval, predict, samples

LOCAL = ZoneInfo("America/Denver")
CANDIDATE = "Refit Transformer"


def write(path, obj, exclusive=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x" if exclusive else "w", encoding="utf-8") as out:
        json.dump(obj, out, allow_nan=False, separators=(",", ":"))
        out.write("\n")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def forecast(rows, today, report):
    if rows[-1][0] != str(today - GAP * DAY):
        raise ValueError("Stale observations")
    if any(r[3] is None for r in rows[-7:]):
        raise ValueError("Missing recent temperature")
    x, y = samples(rows)
    fixed, width = load()
    preds = predict(fixed, x[-1:])[:, 0, :]
    bounds = interval(preds, width)
    # The last y row ends at the cutoff. No future or incomplete labels enter fit.
    new = predict(fit(x[:len(y)], y), x[-1:])[-1, 0]
    issued = datetime.now(timezone.utc)
    if issued.astimezone(LOCAL).date() != today:
        raise ValueError("Issue date changed during training")
    return dict(issue=str(today), utc=issued.isoformat(timespec="seconds"),
                cutoff=rows[-1][0], revision=os.getenv("GITHUB_SHA", "local"),
                version=VERSION, torch=str(torch.__version__),
                snapshot=hashlib.sha256(csv_text(rows).encode()).hexdigest(),
                primary=report["champion"],
                dates=[str(today + DAY*i) for i in range(1, H+1)],
                predictions={k: v.round(3).tolist() for k, v in zip((*NAMES, CANDIDATE), [*preds, new])},
                bounds={k: [a[i].round(3).tolist() for a in bounds] for i, k in enumerate(NAMES)})


def reconcile(issues, records, first):
    """Keep the earliest observed value for scoring, count subsequent revisions separately."""
    revisions = set()
    scores = defaultdict(list)
    for issue in issues:
        for i, day in enumerate(issue["dates"]):
            # Keep settled targets even if the latest upstream extract drops a date.
            if day in records and records[day][0] is not None:
                value, status = records[day]
                observed = first.setdefault(day, [value, status])[0]
                if value != observed:
                    revisions.add(day)
            elif day in first:
                observed = first[day][0]
            else:
                continue
            for name, curve in issue["predictions"].items():
                band = issue["bounds"].get(name)
                covered = None if not band else band[0][i] <= observed <= band[1][i]
                scores[(issue["version"], name)].append((abs(curve[i]-observed), covered, i, day))
    summary = []
    for (version, name), points in scores.items():
        days = sorted(set(p[3] for p in points))
        def mae(subset):
            return round(float(np.mean([p[0] for p in subset])), 2) if subset else None
        valid = [p[1] for p in points if p[1] is not None]
        summary.append(dict(version=version, name=name, n=len(points), days=len(days),
                            coverage=round(float(np.mean(valid)), 3) if valid else None,
                            mae=mae(points), recent=mae([p for p in points if p[3] >= days[-30:][0]]),
                            leads=[mae([p for p in points if p[2] == i]) for i in range(H)]))
    return summary, len(revisions)


def season(rows):
    # Compare against prior complete water years on the same month and day.
    year = int(rows[-1][0][:4]) + int(rows[-1][0][5:7] >= "10")
    start = f"{year - 1}-10-01"
    history = defaultdict(list)
    for d, _, swe, *_ in rows:
        if "2010-10-01" <= d < start:
            history[d[5:]].append(swe)
    return [[d, swe, round(float(np.median(history[d[5:]])), 2)]
            for d, _, swe, *_ in rows if d >= start]


def publish(folder):
    today = datetime.now(LOCAL).date()
    path = folder / "issues" / f"{today}.json"
    if path.exists():
        print("Already issued", today)
        return
    rows = download(today - GAP*DAY)
    report = read(ROOT / "benchmark.json")
    current = forecast(rows, today, report)
    issues = [read(f) for f in sorted((folder / "issues").glob("*.json"))] + [current]
    observations = folder / "observations.json"
    first = read(observations) if observations.exists() else {}
    summary, revisions = reconcile(issues, {r[0]: (r[1], r[-1]) for r in rows}, first)
    alerts = []
    if len(issues) > 1 and issues[-2]["issue"] != str(today - DAY):
        alerts.append("A scheduled issue is missing")
    current_scores = {s["name"]: s for s in summary if s["version"] == VERSION}
    main = current_scores.get(current["primary"])
    if main and main["days"] >= 30:
        if main["recent"] > 1.1 * current_scores["Persistence"]["recent"]:
            alerts.append("30-day error exceeds persistence by over 10%")
        if main["coverage"] < .65:
            alerts.append("Interval coverage below 65%")
    for message in alerts:
        print("::warning::" + message)
    # Retain the launch series and a compact daily delta for replay after revisions.
    previous = folder / "inputs.csv"
    series = csv_text(rows)
    if previous.exists():
        changes = sorted(set(series.splitlines()) - set(previous.read_text().splitlines()))
        write(folder / "updates" / f"{today}.json", changes, True)
    previous.write_text(series)
    write(path, current, True)
    write(observations, first)
    write(folder / "latest.json", dict(current=current, report=report, history=rows[-30:],
          snow=season(rows), scores=summary, revised=revisions, runs=len(issues), warnings=alerts,
          start=issues[0]["issue"], count=len(rows), settled=len(first),
          archive=[dict(issue=r["issue"], version=r["version"], dates=r["dates"],
                        values=r["predictions"][r["primary"]],
                        actual=[first.get(d, [None])[0] for d in r["dates"]]) for r in issues[-30:]]))
    print("Issued", current["issue"], "using", current["cutoff"], "through", current["dates"][-1])
    print("Unique observed targets", len(first), "revised", revisions)


if __name__ == "__main__":
    output = Path(sys.argv[1])
    output.mkdir(parents=True, exist_ok=True)
    publish(output)
