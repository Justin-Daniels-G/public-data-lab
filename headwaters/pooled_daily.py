"""Pair the shared Transformer with actual archived tree forecasts on identical inputs."""

import hashlib
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
from daily import read, write
from feeds import csv_text, read_csv, DAY
from regional import MT
from melt import VERSION as RUNOFF, features, SITES, DAYS
from pooled import load, predict, WEIGHTS, VERSION


def issue(net, site, rows, source, today):
    digest = hashlib.sha256(csv_text(rows).encode()).hexdigest()
    dates = [str(today + DAY * d) for d in range(1, DAYS + 1)]
    if (
        source["snapshot"] != digest
        or source["site"] != site
        or source["version"] != RUNOFF
        or source["issue"] != str(today)
        or source["dates"] != dates
        or rows[-1][0] != source["cutoff"]
        or source["cutoff"] != str(today - 2 * DAY)
    ):
        raise ValueError("Unmatched runoff record")
    x, q, _ = features(rows)
    shared = predict(net, site, x, q, np.array([len(rows) - 1]))[0]
    return dict(
        site=site,
        issue=str(today),
        cutoff=source["cutoff"],
        dates=dates,
        utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        snapshot=digest,
        weights=hashlib.sha256(WEIGHTS.read_bytes()).hexdigest(),
        revision=os.getenv("GITHUB_SHA", "local"),
        runoffVersion=RUNOFF,
        trees=source["models"]["Boosted trees"]["flow"],
        shared=shared.round(3).tolist(),
    )


def score(records, seen):
    errors = []
    for record in records:
        for i, target in enumerate(record["dates"]):
            if target in seen:
                errors.append(
                    [abs(record[k][i] - seen[target][0]) for k in ("trees", "shared")]
                )
    return dict(
        pairs=len(errors),
        mae=np.mean(errors, axis=0).round(4).tolist() if errors else None,
    )


def refresh(folder):
    net = load()
    today = datetime.now(MT).date()
    root = folder / "pooled" / VERSION
    results = {}
    for site in SITES:
        source = folder / "runoff" / RUNOFF / site
        base = root / site
        path = base / "issues" / f"{today}.json"
        try:
            if not path.exists():
                inputs = (
                    source
                    if site in ("eagle", "roaring")
                    else folder / "regional" / site
                )
                rows = read_csv(inputs / "inputs.csv")
                record = issue(
                    net, site, rows, read(source / "issues" / path.name), today
                )
                if today != datetime.now(MT).date():
                    raise ValueError("Issue date rolled over")
                write(path, record, True)
            records = [read(p) for p in sorted(path.parent.glob("*.json"))]
            results[site] = dict(
                current=read(path), **score(records, read(source / "observations.json"))
            )
        except (OSError, ValueError, KeyError, IndexError, TypeError) as err:
            print(f"::warning::{site} withheld: {err}")
    write(
        root / "latest.json",
        dict(version=VERSION, sites=results, missing=sorted(set(SITES) - set(results))),
    )


if __name__ == "__main__":
    refresh(Path(sys.argv[1]))
