"""Prospective weather comparison. Keep previous daily feeds independent."""
from datetime import datetime, timezone
from pathlib import Path
import os
import sys
import numpy as np
import torch

from daily import read, write
from feeds import DAY, csv_text, get, read_csv
from melt import VERSION as RUNOFF, SITES, features
from pooled import load, VERSION as BASE, WEIGHTS
from regional import BASINS, MT, weather, DAYS
from weather_head import VERSION, digest, inputs, states, fit, restore, breakdown
import hashlib

POINTS = {"eagle": "39.6167,-106.3833", "roaring": "39.0167,-107.0500"}
API = "https://api.weather.gov/"


def outlook(site, today):
    if site in BASINS:
        grid = BASINS[site][2]
    else:
        p = get(API + "points/" + POINTS[site])["properties"]
        grid = f"{p['gridId']}/{int(p['gridX'])},{int(p['gridY'])}"
    response = get(API + "gridpoints/" + grid)
    if not response["properties"]["@id"].endswith("/" + grid):
        raise ValueError("Wrong weather grid")
    return dict(grid=grid, **weather(response, today, datetime.now(timezone.utc)))


def validate(site, today, rows, source, wx):
    targets = [str(today + i * DAY) for i in range(1, DAYS + 1)]
    if (source["site"] != site or source["issue"] != str(today)
            or rows[-1][0] != source["cutoff"] or rows[-1][0] != str(today - 2*DAY)
            or source["snapshot"] != hashlib.sha256(csv_text(rows).encode()).hexdigest()
            or source["weights"] != digest(WEIGHTS)
            or source["dates"] != targets or [d[0] for d in wx["days"]] != targets):
        raise ValueError("Unmatched inputs")


@torch.no_grad()
def issue(net, head, site, today, rows, source, wx, path):
    validate(site, today, rows, source, wx)
    x, q, _ = features(rows)
    h = states(net, site, x, np.array([len(q)-1]))
    t, r = np.array([day[1:] for day in wx["days"]]).T
    w = inputs(t[None], r[None])
    delta = net.output(h)
    control = torch.expm1(torch.log1p(torch.tensor(q[-1])) + delta.double()).clamp_min(0)
    if not np.allclose(control[0].numpy(), source["shared"], atol=0.003):
        raise ValueError("Masked forecast did not reproduce")
    updated = np.maximum(0, np.expm1(np.log1p(q[-1]) + (delta + head(h, w))[0].numpy()))
    now = datetime.now(timezone.utc)
    if not np.isfinite(updated).all() or now.astimezone(MT).date() != today:
        raise ValueError("Invalid issue")
    return dict(site=site, issue=str(today), utc=now.isoformat(), dates=source["dates"],
                cutoff=source["cutoff"], snapshot=source["snapshot"], weather=wx,
                weights=digest(path), base=source["weights"], revision=os.getenv("GITHUB_SHA"),
                shared=source["shared"], trees=source["trees"], adjusted=updated.round(3).tolist())


def scores(records, seen):
    errors = [[abs(record[k][i] - seen[target][0]) for k in ("trees", "shared", "adjusted")]
              for record in records for i, target in enumerate(record["dates"]) if target in seen]
    return dict(pairs=len(errors), mae=np.mean(errors, axis=0).round(4).tolist() if errors else None)


def publish(folder):
    torch.set_num_threads(1)
    net = load()
    root = folder / "weather" / VERSION
    path = root / "weights.json"
    if not path.exists():
        fit(net, path)
    head = restore(path)
    report = root / "breakdown.json"
    if not report.exists():
        write(report, breakdown(net), True)
    today = datetime.now(MT).date()
    sites = {}
    for site in SITES:
        runoff = folder / "runoff" / RUNOFF / site
        target = root / site / "issues" / f"{today}.json"
        try:
            if not target.exists():
                base = folder / "pooled" / BASE / site / "issues" / target.name
                data = folder / "regional" / site if site in BASINS else runoff
                rows = read_csv(data / "inputs.csv")
                result = issue(net, head, site, today, rows, read(base), outlook(site, today), path)
                write(target, result, True)
            records = [read(f) for f in sorted(target.parent.glob("*.json"))]
            sites[site] = dict(current=read(target), **scores(records, read(runoff / "observations.json")))
        except (ValueError, OSError, KeyError, IndexError, TypeError) as exc:
            print(f"::warning::{site} withheld: {exc}")
    write(root / "latest.json", dict(version=VERSION, issue=str(today), sites=sites,
          missing=sorted(set(SITES)-set(sites)), examples=read(path)["examples"]))


if __name__ == "__main__":
    publish(Path(sys.argv[1]))
