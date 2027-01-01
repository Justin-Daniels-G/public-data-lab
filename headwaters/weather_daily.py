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
from settlement import SCHEMA, ERRORS, check, archive_rows, available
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


def matches_control(replayed, archived):
    """Absolute tolerance in ft³/s across five matching leads, even at high flow."""
    values = np.asarray(replayed, dtype=float)
    expected = np.asarray(archived, dtype=float)
    return (values.shape == expected.shape == (DAYS,)
            and np.isfinite(values).all() and np.isfinite(expected).all()
            and np.allclose(values, expected, atol=0.003, rtol=0))


@torch.no_grad()
def issue(net, head, site, today, rows, source, wx, path):
    check(source, site, BASE, weights=digest(WEIGHTS))
    validate(site, today, rows, source, wx)
    x, q, _ = features(rows)
    h = states(net, site, x, np.array([len(q)-1]))
    t, r = np.array([day[1:] for day in wx["days"]]).T
    w = inputs(t[None], r[None])
    delta = net.output(h)
    control = torch.expm1(torch.log1p(torch.tensor(q[-1])) + delta.double()).clamp_min(0)
    if not matches_control(control[0].numpy(), source["shared"]):
        raise ValueError("Masked forecast did not reproduce")
    updated = np.maximum(0, np.expm1(np.log1p(q[-1]) + (delta + head(h, w))[0].numpy()))
    now = datetime.now(timezone.utc)
    if not np.isfinite(updated).all() or now.astimezone(MT).date() != today:
        raise ValueError("Invalid issue")
    return dict(site=site, version=VERSION, schema=SCHEMA, issue=str(today), utc=now.isoformat(), dates=source["dates"],
                cutoff=source["cutoff"], snapshot=source["snapshot"], weather=wx,
                weights=digest(path), base=source["weights"], revision=os.getenv("GITHUB_SHA"),
                shared=source["shared"], trees=source["trees"], adjusted=updated.round(3).tolist())


def scores(records, seen):
    errors = [[abs(record[k][i] - seen[target][0]) for k in ("trees", "shared", "adjusted")]
              for record in records for i, target in enumerate(record["dates"]) if target in seen]
    return dict(pairs=len(errors), mae=np.mean(errors, axis=0).round(4).tolist() if errors else None)


def monitor(records, seen, today):
    """Track missing readings and weight target dates equally across overlapping issues."""
    from collections import defaultdict
    from datetime import date

    cutoff = today - 2 * DAY
    by_date = defaultdict(list)
    leads = [[] for _ in range(DAYS)]
    pending, missing, keys = [], [], set()
    for record in records:
        for i, target in enumerate(record["dates"]):
            day = date.fromisoformat(target)
            if day != date.fromisoformat(record["issue"]) + (i + 1) * DAY:
                raise ValueError("Unexpected forecast lead")
            key = (record["issue"], target)
            if key in keys:
                raise ValueError("Duplicate forecast")
            keys.add(key)
            if day > cutoff:
                pending.append(day)
            elif target not in seen:
                missing.append(target)
            else:
                errors = [abs(record[k][i] - seen[target][0])
                          for k in ("trees", "shared", "adjusted")]
                if not np.isfinite(errors).all():
                    raise ValueError("Nonfinite error")
                leads[i].append(errors)
                by_date[day].append(errors)

    def mean(rows):
        return np.mean(rows, axis=0).round(4).tolist() if rows else None

    days = sorted(by_date)
    daily = {d: np.mean(by_date[d], axis=0) for d in days}
    recent = [d for d in days if d > cutoff - 30 * DAY]
    return dict(
        issues=len(records), cutoff=str(cutoff), dates=len(days),
        pending=len(pending), missing=len(missing), missingDates=len(set(missing)),
        nextCheck=str(min(pending) + 2 * DAY) if pending else None,
        latest=str(days[-1]) if days else None,
        mae=mean(list(daily.values())), recentMae=mean([daily[d] for d in recent]),
        daily=[dict(date=str(d), mae=daily[d].round(4).tolist(), n=len(by_date[d]))
               for d in recent],
        leads=[dict(n=len(rows), mae=mean(rows)) for rows in leads],
    )


def publish(folder):
    torch.set_num_threads(1)
    root = folder / "weather" / VERSION
    path = root / "weights.json"
    if not path.exists():
        if any(root.glob("*/issues/*.json")):
            raise ValueError("Restore archived weather weights before continuing")
        fit(load(), path)
    report = root / "breakdown.json"
    if not report.exists():
        write(report, breakdown(load()), True)
    today = datetime.now(MT).date()
    weights, encoder = digest(path), digest(WEIGHTS)
    if read(path)["base"] != encoder:
        raise ValueError("Incompatible base weights")
    sites, missing = {}, []
    net = head = None
    for site in SITES:
        runoff = folder / "runoff" / RUNOFF / site
        target = root / site / "issues" / f"{today}.json"
        records = archive_rows(target.parent, site, today, VERSION, weights=weights, base=encoder)
        seen = available(read(runoff / "observations.json"), today)
        reason = None
        if not target.exists():
            base = folder / "pooled" / BASE / site / "issues" / target.name
            try:
                reason = "Paired river inputs unavailable"
                source = read(base)
                rows = read_csv(runoff / "snapshots" / f"{today}.csv")
                reason = "Weather outlook unavailable"
                wx = outlook(site, today)
                reason = "Model or input validation failed"
                if net is None:
                    net, head = load(), restore(path)
                result = issue(net, head, site, today, rows, source, wx, path)
                check(result, site, VERSION, weights=weights, base=encoder)
                write(target, result, True)
                records.append(result)
                reason = None
            except ERRORS as exc:
                missing.append(site)
                print(f"::warning::{site} withheld: {exc}")
        if records:
            sites[site] = dict(current=records[-1], **scores(records, seen),
                               monitor=monitor(records, seen, today))
            if reason:
                sites[site]["withheld"] = reason
    write(root / "latest.json", dict(version=VERSION, issue=str(today), sites=sites,
          missing=sorted(missing), examples=read(path)["examples"]))


if __name__ == "__main__":
    publish(Path(sys.argv[1]))
