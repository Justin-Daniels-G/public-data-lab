# How early did the forecasts catch a rise?

The five-seed Transformer flagged high flow in at least one forecast for **all 11 crossing dates** across four gauges in 2024–25. Only **4 of 11** had a forecast issued at least three calendar days ahead that placed the first crossing within a day of the observed date. Three of those four were on the Roaring Fork. On the Poudre, the count was zero.

[Results by gauge](onsets.json) · [Scoring code](onsets.py) · [Average forecast errors](paired.md)

## Which forecasts count?

The [original comparison](paired.md) counted 75 five-day windows where the last reading two days before issue was below the local threshold and at least one target reached it. A river could already have crossed by the time the forecast went out.

For this check I kept only forecasts where the daily means for the two preceding days **and the issue date** all stayed below the gauge’s 2010–22 90th percentile. I applied that rule after running all seven methods. The completed issue-day mean was unavailable when the forecast was issued and never enters the models. This retrospective screen cannot identify the first intraday rise or determine what a forecaster knew in real time.

Of 2,801 windows, 2,590 passed the screen. In 54 of them at least one of the next five daily means reached the threshold. A forecast gets a hit if it reaches the threshold anywhere in such a window. A false alarm means the forecast reached it and all five observations stayed below it. These counts describe overlapping windows.

For timing, count each gauge and first observed crossing date once. A date earns credit if at least one forecast meets the stated condition. **Early and within a day** requires both conditions in the same forecast. Lead is measured in calendar days from issue to observed crossing. Storms and snowmelt can affect several gauges together, so the 11 dates can represent fewer independent events.

| Method | Hits / 54 | False alarms / 2,536 | Dates caught / 11 | Exact date | Within a day | Early and within a day |
|---|---:|---:|---:|---:|---:|---:|
| Repeat last reading | 0 | 0 | 0 | 0 | 0 | 0 |
| Ridge | 5 | 1 | 2 | 1 | 1 | 1 |
| Trees | 16 | 17 | 6 | 3 | 4 | 3 |
| Single Transformer | 26 | 24 | 9 | 6 | 8 | 4 |
| Five-seed Transformer | 31 | 20 | 11 | 6 | 8 | 4 |
| Half trees, half five seeds | 18 | 12 | 8 | 3 | 4 | 2 |
| Trees with yesterday’s flow | 15 | 3 | 5 | 2 | 4 | 3 |

Repeating a reading below the threshold can never flag a crossing. Yesterday’s flow helped the trees reduce false alarms, but their hit count fell by one.

## How close were the peaks?

Compare the highest forecast daily mean with the highest observed daily mean in each of the 54 crossing windows, including misses. Bias is forecast minus observed. For peak timing I take the first maximum in a tie. A flat forecast therefore always gets a day-one peak.

| Method | Mean absolute peak error (ft³/s) | Peak bias (ft³/s) | Mean absolute peak timing error (days) |
|---|---:|---:|---:|
| Repeat last reading | 842 | −842 | 3.31 |
| Ridge | 671 | −671 | 0.78 |
| Trees | 545 | −528 | 0.72 |
| Single Transformer | 383 | −322 | 0.70 |
| Five-seed Transformer | 370 | −277 | 0.83 |
| Half trees, half five seeds | 436 | −407 | 0.69 |
| Trees with yesterday’s flow | 544 | −531 | 0.94 |

Each window has equal weight. Larger rivers can dominate the magnitude errors, and the five-day window can end before the river crests. The [data file](onsets.json) reports each gauge separately. In the 2026 replay, two of 1,359 windows lacked complete observations through issue day. The remaining 1,357 had no crossings or false alarms, so they tell us nothing about catching rises.

## A forecast that put the crossing two days too late

The simulated June 3, 2024 five-seed forecast put the Poudre’s first crossing on June 8. The observed daily mean first reached the 542.3 ft³/s threshold on June 6. The forecast counted as a hit but missed the date by two days. It peaked at 572 ft³/s against an observed 987 in the same five days.

Even this stricter check can include a rise already in progress. On June 5, the daily mean was only 404 ft³/s, yet the [revised five-minute record](inputs/morning.csv) first reached 544 at 5:35 a.m. MDT. An instantaneous reading and a daily mean measure different things. The archived data cannot establish when those readings were first available.

These years have been inspected repeatedly. The timing rules are exploratory, and the percentile has no flood-warning significance. I would keep scoring the frozen forecasts on future runoff seasons before choosing a model for rises.

## Reproduce

With the [Headwaters dependencies](../headwaters/requirements.txt) installed, run these commands from the repository root. The replay checks the model fingerprint, calendar and thresholds against the prior study. It writes only the historical results file.

```sh
python studies/onsets.py
python -m unittest discover -s studies -p test_onsets.py
```
