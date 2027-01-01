# Can a lower average error hide more missed rises?

**Yes. I kept local trees as the reference.** Averaging tree and ridge forecasts reduced average error at three gauges. Across all four rivers the blend caught 117 of 418 rising windows, down from 154 for trees. It also raised fewer false alarms, 28 versus 52. Those counts describe overlapping five-day windows. Several can come from one rise.

At Fort Collins, the blended forecast cut average error by 1.54 ft³/s. It flagged 10 of 109 crossing windows, compared with 17 for trees. The forecasts underpredicted five-day peaks by 429 ft³/s on average in high windows, compared with 328 for trees.

## Where the average improved

All errors are mean absolute errors in ft³/s. Each cell compares **trees → blend**. Each window gets equal weight within a gauge. The last column counts years when the blend beat trees on all windows combined.

| Gauge | Windows | All | High | Other | Years won |
|---|---:|---:|---:|---:|---:|
| Poudre | 3,480 | 65.30 → 63.76 | 396.99 → 387.07 | 38.41 → 37.54 | 7 of 10 |
| Clear Creek | 3,541 | 22.01 → 21.81 | 106.38 → 103.87 | 14.51 → 14.51 | 6 of 10 |
| Eagle | 3,550 | 82.53 → 83.53 | 416.14 → 409.87 | 44.41 → 46.25 | 4 of 10 |
| Roaring Fork | 3,548 | 141.30 → 140.09 | 701.92 → 673.48 | 73.65 → 75.73 | 2 of 10 |

Roaring Fork illustrates how the weighting matters. The blend won only two years there. Its gains on large misses outweighed smaller losses elsewhere.

## What the blend traded away

A high window reaches the gauge’s historical 90th percentile on any target day. A crossing starts with the last available reading below that threshold and then reaches it. A false alarm starts below, predicts a crossing and stays below throughout the five target days. This threshold is for research only.

| Gauge | High windows | Crossings detected | False alarms | Peak bias (ft³/s) | Peak day error (days) |
|---|---:|---:|---:|---:|---:|
| Poudre | 261 | 17 → 10 of 109 | 13 → 5 | −328 → −429 | 1.47 → 1.38 |
| Clear Creek | 289 | 40 → 28 of 87 | 12 → 4 | −48 → −84 | 0.85 → 0.80 |
| Eagle | 364 | 52 → 41 of 110 | 8 → 4 | −300 → −411 | 1.14 → 1.12 |
| Roaring Fork | 382 | 45 → 38 of 112 | 19 → 15 | −327 → −448 | 1.19 → 1.16 |

Peak bias is forecast maximum minus observed maximum on high windows. Peak day error is the absolute difference in the first day of each maximum. The blend placed peaks slightly closer in time at every gauge but underestimated their size more severely. A point forecast crossing the threshold has no probability attached.

## Reproduce the comparison

An external review suggested this 50/50 average and reported its historical errors. I reproduced the comparison and added crossing counts, peak errors and a breakdown for lower flows. This is exploratory. I knew the historical averages before testing the tradeoff.

- Refit once per October–September water year from 2017 through 2026. Use only complete training windows with all five labels available by the September 30 boundary. The first test cutoff can be September 30. Issue two days later and predict days one through five after issue. Keep all targets in the water year.
- Use the same 13 trailing features and eligible dates for each model. Standardize ridge inputs on training data only. Fit five median tree models. Average their predictions with ridge in flow units. The original v1.4 blend uses analogues and trees, a separate comparison.
- Estimate each threshold from available daily flows through that year’s training boundary. Use archived readings, which may include revisions. Water years overlap in training data and successive forecast windows share outcomes.
- For the table, weight yearly errors by the corresponding number of windows. Sum counts. The [yearly results](water-years.csv) include persistence and ridge and leave high-flow metrics blank for years without high windows.

From the repository root, install the [Headwaters dependencies](../headwaters/requirements.txt) and run `python studies/water_years.py`. The [script](water_years.py) prints CSV without changing any forecast or fetching live data.
