# Does the morning reading help predict the next five days?

Across 14,119 historical forecasts on four Colorado rivers, the trees using morning flow had lower mean absolute error than the prior-day trees in **40 of 40 gauge-years**. The median reduction was **10.0%**. They also beat repeating the morning reading in all 40, with a median reduction of 23.6%. The benefits were larger on the Eagle and Roaring Fork than on the Poudre.

[Explore results](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#results) · [Yearly errors](morning-years.csv) · [Fixed replay](morning.json) · [Climate tests](climate.md) · [Forecast log](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#monitor)

## Ten water years

I refit the models before each water year from 2017 through 2026 using eligible examples starting in 2010. Each fit stops with targets through September 30. The first possible forecast uses a daily cutoff on that date, an October 2 issue and October 3–7 targets. Five-day windows overlap. I score each forecast by averaging its five absolute errors, then average all forecasts at a gauge within a water year. The table reports the median of ten annual percentage reductions per gauge. The overall median uses all 40 reductions.

| Gauge | vs. original trees | vs. trees with yesterday’s mean | vs. repeating morning flow |
|---|---:|---:|---:|
| Poudre | 13.4% | 5.6% | 14.7% |
| Clear Creek | 19.6% | 8.6% | 25.0% |
| Eagle | 20.3% | 12.4% | 24.1% |
| Roaring Fork | 20.3% | 12.9% | 25.2% |

All three flow readings were present for 13,266 windows. For the other 853, both morning methods used the same prior-day prediction, falling back again to the original trees if necessary. The annual results use the [same windows](water-years.md) as the earlier tree study. They include revised agency values. The rivers share weather, the fits share history and several evaluation years informed earlier studies. These are dependent comparisons from an exploratory replay.

## Frozen model for new dates

The [primary five-day forecast](../headwaters/morning_daily.py) uses one fixed fit per gauge and lead through December 31, 2022. I replayed those exact weights on the same [corrected calendar](calendar.md) as the prior-day trees. These results and the rolling refits above share some dates.

| Gauge | Targets | Three readings / forecasts | Original trees | Prior day | Repeat morning | Morning trees | Prior day minus morning trees, 95% range |
|---|---|---:|---:|---:|---:|---:|---:|
| Poudre | 2024–25 | 660 / 711 | 46.15 | 42.43 | 49.91 | 40.22 | −0.09 to 4.98 |
| Clear Creek | 2024–25 | 571 / 696 | 18.83 | 16.32 | 21.68 | 15.01 | 0.18 to 2.68 |
| Eagle | 2024–25 | 645 / 683 | 81.73 | 73.51 | 95.03 | 65.08 | 3.295 to 14.643 |
| Roaring Fork | 2024–25 | 704 / 711 | 121.63 | 113.06 | 135.34 | 96.35 | 6.97 to 29.21 |
| Poudre | 2026 | 330 / 332 | 28.43 | 27.31 | 31.57 | 27.11 | −1.40 to 1.60 |
| Clear Creek | 2026 | 313 / 336 | 10.96 | 9.61 | 9.89 | 8.71 | 0.02 to 1.86 |
| Eagle | 2026 | 337 / 345 | 33.51 | 29.24 | 34.70 | 27.06 | 0.37 to 4.65 |
| Roaring Fork | 2026 | 346 / 346 | 89.93 | 80.06 | 87.69 | 71.15 | 3.040 to 15.805 |

Errors are in ft³/s. Positive differences favor the morning trees. Both Poudre ranges include zero. The intervals reuse 4,000 paired draws of 30-day calendar blocks per gauge and period. They describe sampling variability for fixed fits and do not adjust for testing multiple ideas. The [data](morning.json) also give errors by lead and on complete windows with yesterday’s reading and all three samples, including persistence at yesterday’s mean. The morning model beat both persistence rules on that subset in all eight comparisons. It did worse than the prior-day trees on day two of the Poudre’s 2026 replay.

## Why these observations?

[Western US research](https://hess.copernicus.org/articles/29/5453/2025/hess-29-5453-2025.html) found that recent flow can improve streamflow estimates, while sharp peaks can depend on much shorter weather events. [Gauch and colleagues](https://hess.copernicus.org/articles/25/2045/2021/index.html) studied how to combine hourly and daily information in rainfall–runoff models. Here I tested a simpler question with the existing boosted trees. Can a few readings from the last twelve hours improve the forecast beyond repeating the newest one?

- The existing daily features, including snow, temperature, precipitation, season and recent flows, end two days before issue. Targets are the next five daily means, starting tomorrow.
- [USGS continuous discharge](https://api.waterdata.usgs.gov/docs/ogcapi/migration/) adds 02, 08 and 14 UTC samples on the UTC issue date. The first is the previous evening in Colorado. The last is 7 a.m. MST or 8 a.m. MDT, 97 minutes before the scheduled run. These are instantaneous readings. Only daily means settle forecasts.
- The added features are the log of one plus the last reading and its log differences from the daily cutoff and from six and twelve hours earlier. Each tree ensemble predicts the log change from the last sample, using the [original tree settings](../headwaters/melt.py). This comparison tests the full change in inputs, available training rows and forecast anchor together.
- The [archive](inputs/morning/) contains flows in ft³/s for USGS 06752260, 06719505, 09070000 and 09085000, parameter 00060, statistic 00011. I retained finite positive values through 100,000 with no qualifier or only REVISED. Blanks stay missing. The archive dates are measurement times. Agency revisions and transmission delays prevent reconstructing exact historical availability.
- The workflow saves the seven daily controls under `trial/1.7`, then verifies the dated runoff snapshot and frozen model fingerprint. It publishes one comparison under `morning/1.0` with the morning trees marked as primary, the morning persistence rule and the seven daily controls. All nine methods share target dates and scores include fallback days. It never fills a missed date later. The log scores each distinct target date equally and shows method comparisons after 30 scored dates at the gauge.

The frozen tree files store exact numeric splits. At some split points, two CPU implementations of the logarithm differed in the last binary digit and sent an observation to different leaves. [The input transformation](../headwaters/flow_log.py) now evaluates the logarithm at 60 decimal digits before converting to a float. The published replay values and model weights are unchanged.

## Does it catch the first rise?

I excluded windows where any of the three readings was missing or already at or above the gauge’s training-period 90th percentile. As in the [timing audit](onsets.md), I also required daily means through the issue date to be below the threshold. I applied the daily check **after** forecasting. These screens leave 2,361 eligible windows in 2024–25. Of those, 51 contained a crossing, representing 11 gauge and date combinations. There were no crossings in the 2026 replay.

| Method | Hits / 51 | False alarms / 2,310 | Distinct dates caught / 11 | Early and within a day / 11 |
|---|---:|---:|---:|---:|
| Original trees | 15 | 15 | 5 | 3 |
| Trees with yesterday’s flow | 14 | 3 | 5 | 3 |
| Five-seed Transformer | 30 | 19 | 11 | 4 |
| Morning trees | 14 | 2 | 6 | 2 |

The last column requires a forecast at least three calendar days ahead of the crossing that places it within one day of the observed date. The Transformer caught more rises and produced more false alarms. These few dates can reflect shared runoff episodes. This threshold has no flood-warning meaning.

On [June 5, 2024](rises.md), the revised Poudre samples were 163, 249 and 610 ft³/s. The last already exceeded 542.3. The morning model predicted a peak of 561 versus the observed 987. Repeating 610 came closer. The rise was underway, so this case gets no early credit.

## Reproduce

From the repository root with the [pinned dependencies](../headwaters/requirements.txt) installed, run the following commands. The first uses saved weights. The second refits every fall.

```sh
python studies/morning_replay.py
python studies/morning_years.py > /tmp/morning-years.csv
diff studies/morning-years.csv /tmp/morning-years.csv
python -m unittest discover -s studies
```

To rebuild the archive into a new directory, run `python studies/collect_morning.py /tmp/usgs-morning`. Later revisions can change the results. To train from scratch use `python studies/morning_replay.py --freeze` in a disposable copy with the `headwaters/morning` weight directory absent. The exporter refuses to overwrite existing weights.
