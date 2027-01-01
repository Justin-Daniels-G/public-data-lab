# Headwaters · Cache la Poudre River

[Explore the forecast](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html) · [Issued predictions](https://github.com/Justin-Daniels-G/public-data-lab/tree/headwaters-data/issues) · [Run history](https://github.com/Justin-Daniels-G/public-data-lab/actions/workflows/headwaters.yml) · [Latest JSON](https://raw.githubusercontent.com/Justin-Daniels-G/public-data-lab/headwaters-data/latest.json)

How well can a mountain snow station and a river gauge predict the next week in Fort Collins? Each morning, four forecasts enter a public archive. Two days after a target date, the next successful run checks the predictions against the first available daily mean. The archive begins January 1, 2027.

## What changed between validation and testing?

I chose the lowest mean absolute error (MAE) across seven forecast days on 2023 observations. The Transformer won that comparison. On the following two years, **ridge regression had 16.1% less error than the fixed Transformer**. Ridge won at every lead. Both models remain in the daily comparison so future outcomes can test whether that advantage holds.

| Model | 2023 MAE | 2024–25 MAE | Day 1 | Day 7 | Test coverage of 80% intervals |
|---|---:|---:|---:|---:|---:|
| Persistence | 102.82 | 53.93 | 41.15 | 62.75 | 79.5% |
| Ridge | 103.66 | **44.43** | 36.41 | 49.05 | 78.3% |
| Transformer | **100.11** | 52.97 | 39.74 | 59.73 | 77.0% |

Errors are in cubic feet per second (ft³/s). Test MAE averages 5,075 errors across 725 overlapping forecast windows. These are historical simulations using observations as retrieved on January 1, 2027. The assumed reporting delay cannot reconstruct the exact provisional data available on past dates. Adjacent windows share outcomes. The [live record](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#record) counts unique observed dates separately from prediction pairs.

### How a forecast works

1. On issue date D in Denver, accept only records through D−2. A January 1 forecast sees December 30 at the latest. The seven targets run from January 2 to January 8, three to nine days beyond the final input.
2. Join observations by agency reporting date. Check stations, units, duplicates, bounds, completeness and response pagination. Preserve dates with missing historical temperature using a missingness flag and a neutral 32°F fill. Stop if the last week lacks temperature or the series lacks required flow, snow or precipitation.
3. Feed the last 56 days of flow, snow water equivalent, temperature, daily precipitation increments, a missingness indicator and calendar sine/cosine into the learned models. Accumulated precipitation resets October 1. Negative precipitation corrections are clipped to zero.
4. Persistence repeats the last reading. Ridge uses the latest inputs, 7- and 28-day averages and short-term flow change. The PyTorch Transformer embeds eight multivariate weekly patches, adds learned positions and processes them through four attention heads. Both learned models estimate seven changes from the last log flow. Invert log1p and constrain discharge to nonnegative values.
5. The fixed models fit target windows within 2010–22. The 359 validation windows in 2023 set the primary and estimate an 80th percentile absolute log error separately for each model and lead. The test spans 2024–25 with full target windows inside the split. Coverage can shift. The ranges are empirical and apply to individual days.
6. Refit a separate Transformer daily with all complete labels through the cutoff. This candidate has no calibrated interval yet. It never replaces the fixed model automatically.

### Research

[RiverFormer](https://arxiv.org/abs/2611.37214) motivated the parallel seven-day discharge prediction. [PatchTST](https://arxiv.org/abs/2211.14730) motivated patching the time axis. This local adaptation mixes channels within a patch and uses recent measured discharge. RiverFormer instead models catchment state from meteorological history and uses numerical weather forecasts. Headwaters omits future weather, reservoir operations and diversions. The gauge measures managed river flow. Snowpack at one point cannot describe the whole basin or establish causality.

### Daily operation

[GitHub Actions](../.github/workflows/headwaters.yml) runs at 15:37 UTC, on relevant code changes and on manual dispatch. The job checks the archived parameters, pulls two public APIs and pushes only generated outputs to [headwaters-data](https://github.com/Justin-Daniels-G/public-data-lab/tree/headwaters-data). Forecast files are created exclusively by issue date. Repeat runs on the same date skip publication. A failed job leaves the prior record intact. To recover, inspect the run, resolve the input or code issue, and dispatch again. Never backdate missed forecasts.

| File on the data branch | Use |
|---|---|
| issues/YYYY-MM-DD.json | Forecast timestamp, station cutoff, code revision, input hash, model version, predictions and bounds |
| inputs.csv | Most recently joined data. Check out the issue's data commit for its original input file. |
| updates/YYYY-MM-DD.json | Added and changed CSV lines since the preceding successful issue |
| observations.json | First observed discharge and approval status by target date |
| latest.json | Recent issues, first-seen scores, changed readings, snow comparison and run warnings |

The app marks a forecast stale after 17:00 UTC the next day. A missing issue triggers a warning on recovery. After 30 distinct observed dates the job warns if the primary's recent MAE exceeds persistence by more than 10% or cumulative interval coverage falls below 65%. Recent MAE pools all scored pairs on the latest 30 observed dates per version. Revisions change future inputs and the revision count, while earlier scores retain the original observation. For a promotion decision, compare the candidate against the incumbent on identical issues and leads, review runoff-season errors and interval calibration, and record the decision under a new version. No long-term skill claim follows from a few days.

### Reproduce locally

Use Python 3.12 on Linux x86-64. From this directory run

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
export OPENBLAS_NUM_THREADS=1
python -m unittest -v
python models.py
python daily.py ../build/forecast
```

The unit tests include an offline replay that checks publication, repeat runs, delayed scoring and recovery from a feed failure. The first two Python checks use the frozen [reference CSVs](reference) only. The filenames identify the last year of each partition. Compare the training output with [benchmark.json](benchmark.json). Small numerical differences are possible across CPU runtimes. The daily job loads [fixed parameters](parameters.json) without pickle. Run `python freeze.py` only to intentionally regenerate the parameters and benchmark. Daily runs require network access. Keep the output directory between runs to retain the record.

For a container run, use a persistent volume.

```sh
docker build -t headwaters .
docker run --rm -v headwaters-state:/data headwaters
```

The standalone [dashboard](index.html) embeds the first published issue for offline use and fetches the public latest issue over HTTPS when hosted. A saved issue is labeled explicitly.

### Public observations

- [USGS 06752260, Cache la Poudre River at Fort Collins](https://waterdata.usgs.gov/monitoring-location/06752260/) via the [Water Data API](https://api.waterdata.usgs.gov/). Daily mean discharge, parameter 00060, statistic 00003. Includes estimated and provisional observations subject to revision.
- [USDA NRCS Joe Wright, 551:CO:SNTL](https://wcc.sc.egov.usda.gov/nwcc/site?sitenum=551) via the [AWDB REST API](https://wcc.sc.egov.usda.gov/awdbRestApi/swagger-ui/index.html). WTEQ and PREC in inches, TAVG in °F. The snow comparison uses prior complete water years from October 2010 onward on matching calendar dates.

Independent research demonstration. Use official agency guidance for flood warnings, navigation and river safety.
