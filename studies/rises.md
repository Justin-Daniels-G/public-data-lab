# Which information helps a five-day forecast catch a rapid rise?

**Try fresher local observations first.** In a Poudre River replay, adding the previous day’s mean reduced average error from 65.30 to 59.70 ft³/s and helped in all ten water years. Whether that reading arrives before the forecast is due remains an open question. [Explore the morning of the rise](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#rises).

[Morning readings](morning.md) extend the comparison to within-day flow changes. The [timing audit](onsets.md) checks whether forecasts preceded a crossing. The [El Niño study](climate.md) tests whether seasonal climate information adds skill over five days.

## Three reasons the June example is difficult

1. **The model sees very few similar rises.** For the frozen Poudre model, 4,041 of 4,513 training windows started below the 2010–22 90th percentile of 542.3 ft³/s. Only 166 reached it, in 35 runs of consecutive cutoff dates. A much narrower filter chosen after seeing June 2024 finds 14 windows starting at 115 or less and reaching at least 987. They form four runs. These counts describe overlapping windows and do not establish a cause.
2. **The river was already changing.** A simulated June 5 issue saw daily means through June 3. June 4 averaged 138. The [revised five-minute record](inputs/morning.csv) rose from 185 at midnight to 610 by 8 a.m. MDT on June 5. USGS marked the values revised in 2025. Instantaneous readings differ from daily means and the archive cannot prove when each value first arrived. The replay never uses June 5’s completed daily mean to forecast that morning.
3. **A typical forecast and a crossing answer different questions.** The local trees minimize absolute error on changes in log flow separately for each lead. A rare high outcome can stay above the median forecast every day even when the chance of at least one high day is meaningful. The shared model also uses absolute loss. Both missed the [June example](README.md).

## Change one input at a time

For each water year from 2017 through 2026, refit the trees on eligible data up to the preceding September 30. Compare all variants on the same 3,480 windows. The reference matches the [earlier rolling comparison](water-years.md) in every year. Thresholds use the same local history from 2010 through each training boundary in every variant. The earlier **fixed** study used one threshold and one model fit, so it has different counts.

| Inputs | MAE (ft³/s) | High-window MAE | Crossings caught out of 109 | False alarms | Years beating reference |
|---|---:|---:|---:|---:|---:|
| Reference, two-day lag | 65.30 | 396.99 | 17 | 13 | — |
| Older history added | 63.38 | 395.12 | 8 | 2 | 6 |
| Canyon flow at the original cutoff | 65.27 | 390.63 | 23 | 14 | 4 |
| Previous day’s local flow added | 59.70 | 362.05 | 26 | 6 | 10 |

The older records added 7,200 complete training windows, including 15 more examples matching the narrow June filter. The upstream variant adds log flow and its difference from local log flow. It had 2,669 usable upstream readings and left other values missing. The last variant uses the same two features from the next local reading instead. It assumes yesterday’s daily mean is available and is a sensitivity test only.

**How much was genuine early detection?** Requiring both the two-day and one-day readings to remain below the threshold leaves 93 crossings. The reference caught 9 with 10 false alarms. The previous-day variant caught 12 with 2 false alarms. The upstream variant caught 14 with 11 false alarms. These are modest gains. The June 8 target still exceeded every tree variant’s prediction. Across the main comparison, any of five observed days reaching the threshold defines a high window. For crossing counts the two-day reading must also be below it. A forecast crossing without an observed crossing is a false alarm.

## Predict the event separately

A standardized logistic regression estimates the chance of at least one crossing. It uses the original inputs plus local flow relative to that year’s threshold. Train only on below-threshold starts. The comparison is the historical crossing frequency by first target month, fit on the same training rows. No synthetic events or held-out outcomes enter training. Both methods use an illustrative 20% decision cutoff. The Brier score measures mean squared probability error, where lower is better.

| Method | Brier score | Hits / 109 | False alarms |
|---|---:|---:|---:|
| Monthly frequency | 0.028570 | 76 | 298 |
| Logistic regression | 0.025939 | 80 | 151 |

The probability model reduced Brier error by 9.2% across 3,290 eligible windows. Of 231 flagged windows, just 80 crossed. In the highest bin, forecasts averaged 64% but only 39% crossed. Calibration needs work. These are research thresholds with no flood warning significance. The models were explored after looking at these years. Future forecasts on independent runoff episodes are the next test.

## An external check on the same five dates

The [NOAA National Water Model](https://water.noaa.gov/about/nwm) medium-range member 1 cycle initialized June 5, 2024 at 00 UTC covered all four gauges. I checked [NWPS gauge identifiers](https://api.water.noaa.gov/nwps/v1/docs/) against the four reach IDs in the archived files. All 120 hourly files used here appeared in the [operational archive](https://storage.googleapis.com/storage/v1/b/national-water-model/o?prefix=nwm.20240605%2Fmedium_range_mem1%2Fnwm.t00z.medium_range.channel_rt_1.) by 06:24 UTC, before the study cutoff of 15:00 UTC. The [hourly extract](noaa-hourly.csv) includes timestamps and object generations. Each daily estimate averages 24 model samples from midnight through 11 p.m. MDT, converted from m³/s to ft³/s. Hourly averages approximate daily gauge means.

| Gauge | USGS | NOAA reach | Local tree MAE | NWM member 1 MAE |
|---|---|---:|---:|---:|
| Poudre | 06752260 | 2900003 | 730.35 | 760.90 |
| Clear Creek | 06719505 | 2885178 | 211.46 | 482.72 |
| Eagle | 09070000 | 1320238 | 1,093.72 | 3,160.54 |
| Roaring Fork | 09085000 | 1324997 | 1,767.88 | 3,884.33 |

These are five daily targets per site from one deliberately difficult case, June 6–10. The local estimates use the original model trained through 2022. On June 8 at Fort Collins, NOAA’s member averaged 1,666 ft³/s and local trees predicted 180 against 987 observed. They missed in opposite directions. NOAA and the local models have different information sets. The current crosswalk alone cannot establish historical routing equivalence. No general ranking follows from this comparison.

## Reproduce and extend

From the repository root with [pinned dependencies](../headwaters/requirements.txt), run the following commands. They read saved inputs and print results. The evidence script reads the committed annual results.

```sh
python studies/rises.py
python studies/evidence.py
python -m unittest discover -s studies
```

- [Historical flow](https://waterdata.usgs.gov/monitoring-location/USGS-06752260/) and [Joe Wright SNOTEL](https://wcc.sc.egov.usda.gov/nwcc/site?sitenum=551) extend the input calendar into 1988. Windows need all required measurements. [Colorado DWR CLAFTCCO](https://dwr.state.co.us/Tools/StationsLite/CLAFTCCO) supplies [daily canyon telemetry](https://dwr.state.co.us/Rest/GET/Help/Api/GET-api-v2-telemetrystations-telemetrytimeseriesday). The study requires positive flow, at least 80 readings, a blank or O station flag and a blank second flag. Review station quality and historical revisions before operational use.
- To fetch an independent copy, run `python studies/collect_poudre.py NEW_DIRECTORY`. Compare it to [the saved extracts](inputs). Agencies may revise readings. To rebuild NOAA’s extract separately install h5py 3.16.0 and run `python studies/noaa_case.py`. This downloads about 360 MiB of partial NetCDF files. [Results by year](rises.json) · [Plot data and paired values](evidence.json).
- Next, capture actual arrival times and first-seen readings before issuing any faster model. Keep scores on real, untouched outcomes. Synthetic hydrographs can test missing data, abrupt rises and sensor failures without counting as additional observed events.
