"""Print the availability-adjusted benchmark without modifying operational files."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "headwaters"))
import freeze
import melt
import models


def build():
    model, _ = freeze.load()
    seven, _, _ = models.benchmark(models.reference(), frozen=model)
    five = {}
    for site in melt.SITES:
        report = melt.study(melt.archive(site))
        report["runs"] = {year: rows["All"] for year, rows in report["runs"].items()}
        five[site] = report
    return dict(seven=seven, five=five, widthOrder=list(melt.NAMES))


if __name__ == "__main__":
    print(json.dumps(build(), indent=2, allow_nan=False))
