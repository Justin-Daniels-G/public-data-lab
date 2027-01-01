"""Decompose the v1.2 masked summer error by the month of the first target."""

import json
import numpy as np
from paired import records, restore, history, windows, infer
from models import ROOT


def summer(site, rows, net):
    _, _, y, _, _, _ = history(rows)
    x = windows(rows, site)
    at = np.array(
        [
            i
            for i in range(9, len(y))
            if "2026-06-01" <= rows[i + 3][0] < "2026-09-01"
            and np.isfinite(x[i - 9]).all()
            and np.isfinite(y[i]).all()
        ]
    )
    errors = infer(net, x[at - 9]) - y[at]
    target = json.loads((ROOT / "registry.json").read_text())["results"][site]["2026"][
        "Summer"
    ]
    if (
        len(at) != target["n"]
        or abs(np.abs(errors).mean() - target["mae"]["Shared encoder"]) > 0.01
    ):
        raise ValueError("Summer error does not reconcile with registered windows")
    output = {}
    for month in ("06", "07", "08"):
        use = np.array([rows[i + 3][0][5:7] == month for i in at])
        output[month] = dict(
            issues=int(use.sum()),
            bias=round(float(errors[use].mean()), 2),
            mae=round(float(np.abs(errors[use]).mean()), 2),
            snow_inches=round(float(np.mean([rows[i][2] for i in at[use]])), 3),
        )
    return output


if __name__ == "__main__":
    net = restore()
    print(
        json.dumps(
            {site: summer(site, rows, net) for site, rows in records().items()},
            indent=2,
        )
    )
