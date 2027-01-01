# What could the model have known on forecast day?

**Ridge regression still won the seven-day test.** Its average error was 44.55 ft³/s against the Transformer’s 53.11, about 16% lower. The Transformer had the smallest error in 2023, the year used to choose the model. The ranking reversed in 2024–25.

The original comparison grouped windows by target year. For a first target of January 1, the forecast would have gone out on December 31 with readings through December 29. That is too early to use a model fitted through December 31. The same problem occurs when 2023 results determine the model choice and interval widths for 2024.

The revised replay admits a window only when its last required training and calibration dates fall on or before the observation cutoff. The first eligible target is January 3 at each of those boundaries. The fixed 2023 calibration is already available by late 2025, so 2026 needs no additional gap. This is a date-based simulation using historical downloads. Actual release times and later gauge revisions may differ.

## Seven days at Fort Collins

The [frozen parameters](../headwaters/parameters.json) are unchanged. Recomputing the 80th percentile of absolute log errors by model and lead leaves 357 calibration windows and 723 overlapping test windows, down from 359 and 725. Coverage is the share of individual readings within the nominal 80% intervals.

| Model | 2023 MAE | 2024–25 MAE | Coverage | Mean width | Interval score |
|---|---:|---:|---:|---:|---:|
| Persistence | 103.389 | 54.079 | 79.61% | 191.74 | 332.86 |
| Ridge | 104.210 | 44.552 | 78.36% | 138.39 | 267.43 |
| Transformer | 100.662 | 53.105 | 76.96% | 157.34 | 283.45 |

Errors, widths and interval scores are in ft³/s. The interval score adds ten times the distance outside the range to its width. Lower is better.

## Five days across Colorado

Each gauge has 359 eligible calibration windows. I recalculated seasonal widths separately for each model and lead using the original rank rule. Only winter widths changed, at three of the four gauges. The table shows boosted trees with the original adaptive widening rule on eligible 2024–25 windows. The number of complete windows varies with station availability.

| Gauge | Windows | MAE | Coverage | Mean width | Interval score |
|---|---:|---:|---:|---:|---:|
| Poudre | 711 | 46.15 | 82.25% | 180.19 | 291.09 |
| Clear Creek | 696 | 18.83 | 88.74% | 76.96 | 98.85 |
| Eagle | 683 | 81.73 | 84.16% | 274.55 | 427.28 |
| Roaring Fork | 711 | 121.63 | 88.72% | 460.68 | 601.53 |

The [full results](calendar.json) include the window boundaries, log widths, fixed alternatives and 2026 follow-up. The original [v1.0](../headwaters/benchmark.json) and [v1.4](../headwaters/runoff.json) reports and daily forecasts retain their original parameters. The separate [June event study](README.md) uses the original v1.5 comparison calendar.

Run `python studies/calendar_replay.py` from the repository root with [pinned dependencies](../headwaters/requirements.txt). It prints JSON and leaves the live records untouched. Run `python -m unittest discover -s headwaters` to check boundary dates and both calendars.
