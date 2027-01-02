# Headwaters · Colorado streamflow

[Explore four watersheds](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html) · [Daily runs](https://github.com/Justin-Daniels-G/public-data-lab/actions/workflows/headwaters.yml) · [Regional archive](https://github.com/Justin-Daniels-G/public-data-lab/tree/headwaters-data/regional)

**[Morning readings](../studies/morning.md)** · Across 14,119 overlapping forecasts in water years 2017–26, trees using morning flow cut error by a median **10%** versus trees using yesterday’s mean. The yearly refits improved on that comparison in all 40 gauge-years. The [climate study](../studies/climate.md) found little extra value from an El Niño and La Niña index at this horizon.

**[Five-day results](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#results)** · In 2024–25, local trees reduced mean absolute error by 28–37% at three gauges versus repeating the last reading. The Poudre gain was smaller and less certain. At Fort Collins, ridge scored 44.07 ft³/s and trees scored 46.15 on 711 overlapping windows. All four 95% intervals for the single Transformer’s error minus tree error include zero. See the [matched dates, thresholds and uncertainty estimates](../studies/paired.md).

**[Primary five-day forecast](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#monitor)** · I chose the morning trees for the daily mean at each of four gauges and five leads. The forecast uses three instantaneous readings ending at 14 UTC. Missing or invalid observations trigger a fixed fallback to trees with yesterday’s daily mean, then to the original trees if yesterday’s mean is unavailable. The first scheduled forecast starts the record. The point forecast has no calibrated range yet. The original comparison retains its own 80% ranges.

The [forecast log](morning_daily.py) scores all nine methods together on the same issue dates and targets. It compares the primary forecast with repeating morning flow and seven daily controls. Those are daily persistence from two days before issue, ridge, original trees, one Transformer, the five-seed mean, its equal-weight blend with trees and trees with yesterday’s mean. Each target date receives equal weight. Keep the five-seed mean as a check on rapid rises. It [caught more crossings](../studies/onsets.md) but also raised more false alarms.

Two steps protect the record. The workflow saves the [daily controls and receipts](field_trial.py) first, then writes the complete nine-method forecast. Both steps verify the same dated runoff snapshot. The daily check records when the pipeline first sees a reading. It cannot determine the precise upstream release time. The older v1.6 weather comparison retains its original dates.

The log shows forecasts immediately. It opens aggregate comparisons after 30 distinct scored target dates per gauge. That display threshold alone cannot justify a model change. Assess independent runoff events, missed rises and false alarms separately.

**[Revised historical comparison](../studies/calendar.md)** · Accounting for the two-day reporting delay at year boundaries leaves 723 seven-day test windows. Ridge still led the Transformer by about 16%. The original v1.0 and v1.4 results below document the experiments as launched.

[What helped catch rapid rises?](../studies/rises.md) In a ten-year Poudre replay, adding yesterday’s flow cut average error by 8.6%. The first release time of each reading still needs verification. [Explore the gauge record](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#rises).

## When a forecast is withheld

The [forecast log](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#monitor) can score an earlier forecast even if a new issue fails. Each gauge tracks first readings through two days before the run. When the combined feed is unavailable, the runoff job requests just the outstanding USGS date range. A missing reading stays overdue until it arrives. A missed forecast remains missing.

The five-day jobs check station, input schema, schedule and model version before grouping records. The paired jobs also verify the encoder and weather weights. An incompatible archive stops the affected job for review. New issues reference the same [dated runoff inputs](https://github.com/Justin-Daniels-G/public-data-lab/tree/headwaters-data/runoff/1.4) under each station’s snapshots folder. Weather records retain the daily outlook values used for inference. The [January 1 archive](https://github.com/Justin-Daniels-G/public-data-lab/tree/ac54ad8e6a270b420fd40a3d537f13ad20137c7c) preserves launch inputs in regional for Poudre and Clear Creek and runoff/1.4 for Eagle and Roaring Fork.

## Does a five-day weather outlook improve the shared Transformer?

[Applied research demo](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#research) · [Model](weather_head.py) · [Issue and scoring code](weather_daily.py) · [Daily evidence](https://github.com/Justin-Daniels-G/public-data-lab/tree/headwaters-data/weather/1.6)

**Decision rule.** Compare mean absolute error on identical gauge, issue and target dates. A lower error for the weather correction supports using that correction at that gauge. Keep the local boosted trees as the operational baseline while evidence accumulates across seasons. Daily forecasts overlap, so the number of matched predictions overstates the number of independent events.

| Research | What Headwaters implements | What differs |
|---|---|---|
| [TimeXer](https://arxiv.org/abs/2402.19072) | Cross-attention between an encoded river history and separate temperature and precipitation tokens | A frozen four-gauge encoder supplies the query. A small network predicts corrections in log flow. |
| [RiverFormer](https://arxiv.org/abs/2611.37214) | Parallel prediction across future days, using weather available at issue time | Five leads, recent discharge measurements and a single mountain weather grid per basin. |

These are local adaptations. The comparison measures the whole correction, including its extra parameters. It cannot isolate the value of cross-attention alone.

### Monitoring new observations

[Open the forecast monitor](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#monitor) · [Latest weather issue and status](https://github.com/Justin-Daniels-G/public-data-lab/blob/headwaters-data/weather/1.6/latest.json)

Each daily issue adds five targets per gauge. A prediction stays pending until its target date is at least two Denver calendar days old. Eligible targets without readings count as overdue. They enter the scores once an observation arrives. Missing values never count as zero error.

The Research tab weights each matched prediction equally. The Forecast log first averages absolute errors across all available leads for each target date, then averages those daily errors. This gives dates with fewer forecasts equal weight. The recent window covers the 30 calendar days ending at the observation cutoff. Lead-specific errors compare the same prediction horizons. Counts describe available evidence and cannot establish independent sample sizes.

### What counts as evidence

The weather head trains on 18,342 complete historical windows ending through December 2022. It sees **observed station weather as a training proxy**. Forecast errors and differences between a grid cell and a mountain station can erode any benefit. No future station observations enter the issued predictions.

For each gauge the job validates the input hash, dates and frozen model against the archived 1.5 prediction. It checks that the unadjusted forecast reproduces, then archives the [NWS grid](https://www.weather.gov/documentation/services-web-api), update time, daily values and predictions. The grid must cover all five Denver calendar days with no gaps or overlaps. An invalid pair is withheld and flagged. The daily score uses first recorded USGS observations and includes only targets with measured flow.

### Did unusually high flows explain the western gains?

The [historical breakdown](https://github.com/Justin-Daniels-G/public-data-lab/blob/a06683ece19a6a52436894a696cfad30a37f7f15/weather/1.6/breakdown.json) separates earlier tree and Transformer errors by whether flow **at the input cutoff** reached each gauge’s pre-2023 90th percentile. Each contribution is the sum of per-issue differences in MAE for that group divided by all eligible issues at the gauge. Positive values favor the Transformer.

None of the 1,359 eligible 2026 issues began at high flow. The Eagle and Roaring Fork advantages therefore came from lower starting flows. A later rise during a forecast is still possible. In 2024–25 the 68 high-flow starts on the Eagle contributed a 4.52 ft³/s disadvantage, outweighing a 1.48 ft³/s advantage on other days. At the Roaring Fork the direction reversed. This is a retrospective diagnostic and leaves the cause of the geographic difference open.

Run `python -m unittest discover` here. After the 1.5 issue exists, run `python weather_daily.py ../build/forecast` with the restored data branch at that path. The first run trains the weather head and saves weights and the diagnostic. Subsequent issues reuse those weights. Archive a new version before changing the model.

## Does one Transformer work across four rivers?

[Compare by forecast day](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#runoff) · [Paired issues](https://github.com/Justin-Daniels-G/public-data-lab/tree/headwaters-data/pooled/1.5) · [Backtest](pooled.json)

One shared Transformer beat local boosted trees on the Eagle and Roaring Fork in 2026. Both gains held at all five leads. These are the original v1.5 point estimates. Use the [corrected comparison](../studies/paired.md) for the current calendar and uncertainty ranges. The table shows mean absolute error in ft³/s across overlapping five-day windows. Lower is better.

| River | 2024–25 trees | Transformer | 2026 trees | Transformer |
|---|---:|---:|---:|---:|
| Poudre | **46.03** | 46.69 | **28.43** | 30.38 |
| Clear Creek | **18.78** | 18.95 | **10.96** | 13.64 |
| Eagle | **81.55** | 84.59 | 33.51 | **30.82** |
| Roaring Fork | **121.36** | 121.93 | 89.93 | **83.69** |

The [training script](pooled.py) pools 18,442 windows ending by December 2022. Each example contains one gauge’s trailing features at seven offsets from 28 days ago through the observation cutoff. The encoder masks incomplete older snapshots, adds learned gauge and position embeddings and uses four attention heads to predict five changes in log flow. It never needs another river’s readings at inference. The two methods differ in architecture, input history and training pool. These retrospective results cannot isolate the effect of pooling.

Run `python pooled.py` here after installing the pinned requirements to rebuild the weights and report offline. Run `python -m unittest discover` to check the evaluation dates, scores and input cutoffs. The [daily job](pooled_daily.py) uses frozen weights and checks the gauge, dates and input hash against each issued tree forecast. It saves both point forecasts with the model hash, then scores matched leads against the first recorded observations. Missing or mismatched inputs withhold that pair. The interval study runs independently.

## Can boosted trees beat the nearest neighbors?

[Explore the four rivers](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#runoff) · [Results by season](runoff.json) · [Daily forecasts](https://github.com/Justin-Daniels-G/public-data-lab/tree/headwaters-data/runoff/1.4)

The fourth basin pairs the [Roaring Fork at Glenwood Springs](https://waterdata.usgs.gov/monitoring-location/USGS-09085000/) with [Schofield Pass](https://wcc.sc.egov.usda.gov/nwcc/site?sitenum=737). The gauge has 6,208 daily readings from January 2010 through December 30, 2026. One mountain station samples only part of this watershed.

Version 1.4 fits a separate median gradient boosting model for each river and lead using training windows through 2022. Each predicts the change in log(1 + flow) from the last reading available two days before issue. The blend averages the tree and Standard forecasts in flow units. Each row compares the same five-day windows within one river.

| 2026 gauge | Issues | Standard MAE | Boosted MAE | Blend MAE |
|---|---:|---:|---:|---:|
| Poudre at Fort Collins | 332 | 29.11 | 28.43 | **28.26** |
| Clear Creek at Golden | 336 | 12.12 | **10.96** | 11.12 |
| Eagle below Gypsum | 345 | 36.78 | **33.51** | 33.98 |
| Roaring Fork at Glenwood Springs | 346 | 96.22 | **89.93** | 91.93 |

Mean absolute error (MAE) is measured in ft³/s. Golden's last eligible target was December 6. Boosted trees beat Standard at each gauge in both 2024–25 and 2026, so the dashboard opens with that model. These are retrospective comparisons. The dated archive tracks how the methods perform on new observations.

For trees and the blend, the interval can widen beyond the seasonal 2023 calibration when recent misses grow. It uses up to 120 fully observed windows and requires at least 60. At Glenwood Springs in 2026, coverage rose from 66.7% to 83.0% for trees, but mean width grew from 223 to 323 ft³/s. The interval score worsened from 474.54 to 487.85. The fixed ranges remain in the historical results for comparison.

## Do snowmelt features narrow the uncertainty?

[Compare five-day intervals](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#runoff) · [Historical results](runoff.json) · [Forecast archive](https://github.com/Justin-Daniels-G/public-data-lab/tree/headwaters-data/runoff/1.3)

The masked Transformer overpredicted June 2026 flow by an average of 59.57 ft³/s in Fort Collins and 31.74 ft³/s in Golden. Joe Wright had almost no snow water left on the input dates. That observation motivated a test of snow depletion. It cannot establish why the model missed. [Rebuild the diagnosis](diagnose.py) or inspect [monthly errors](summer.json).

The [runoff experiment](melt.py) uses the same 40-neighbor forecasting method in both arms. The standard arm already includes snow water and temperature. The second adds seven-day snow loss, depletion relative to the trailing 60-day peak and 14-day warmth above freezing on snow-covered days. These are station-level proxies for melt. Both arms use the same eligible dates, a fixed library through 2022 and no future weather inputs. The new third site pairs [USGS Eagle River below Gypsum](https://waterdata.usgs.gov/monitoring-location/USGS-09070000/) with [NRCS Vail Mountain](https://wcc.sc.egov.usda.gov/nwcc/site?sitenum=842).

| 2026 site | Spring MAE, standard → snow-aware | Summer MAE, standard → snow-aware | All eligible issues | Snow-aware coverage |
|---|---:|---:|---:|---:|
| Fort Collins | 39.62 → 38.83 | 30.97 → 32.72 | 332 | 71.7% |
| Golden | 18.97 → 17.77 | 15.44 → 17.05 | 336 | 76.7% |
| Gypsum | 92.32 → 90.25 | 23.08 → 22.82 | 345 | 73.1% |

Mean absolute errors are in ft³/s. The spring gains did not carry through summer at two sites. In 2024–25 the additional features raised full-period error at all three sites. Standard was the default in version 1.3. Earlier inspection of 2026 and changes to window eligibility make these results exploratory. The daily paired archive supports a prospective assessment.

### Reading the intervals

I calibrated the ranges on 2023 absolute log1p errors separately by gauge, model, lead and season of the first target. For n calibration windows, the half-width on the log scale is the error at sorted rank ceil(0.8 × (n + 1)). Back-transform both ends and clip the lower bound at zero. Each day has an 80% coverage target. The windows overlap and river conditions change, so coverage can fall short. In spring 2026 the snow-aware ranges at Gypsum covered just 60.9% of targets. The interval score adds ten times the distance outside the bounds to the width. Smaller values reward narrow, well-calibrated ranges.

Run the following commands from this directory after installing requirements. The first two rebuild the historical analyses offline. The last command follows the regional refresh, reuses the Poudre and Clear Creek input files and retrieves flow and snow records for the Eagle and Roaring Fork basins through the same two public APIs.

```sh
python diagnose.py
python melt.py
python intervals.py ../build/forecast
```

[Daily interval scoring](intervals.py) retains the first reported outcome even after revisions and compares only matched targets. Each site has its own dated file, source hash and status. A failed site is withheld while other valid sites can publish.

## Weather inputs · Fort Collins and Golden

**Does a weather forecast help predict mountain runoff?** Each day I publish two forecasts for each river. One looks for historical periods with similar flow and snow conditions. The other uses the National Weather Service outlook to refine that search. Both get scored against the same future gauge readings.

| Watershed | Gauge | Mountain station | NWS grid |
|---|---|---|---|
| Cache la Poudre | [Fort Collins](https://waterdata.usgs.gov/monitoring-location/USGS-06752260/) | [Joe Wright](https://wcc.sc.egov.usda.gov/nwcc/site?sitenum=551) | [BOU 35,100](https://api.weather.gov/gridpoints/BOU/35,100) |
| Clear Creek | [Golden](https://waterdata.usgs.gov/monitoring-location/USGS-06719505/) | [Loveland Basin](https://wcc.sc.egov.usda.gov/nwcc/site?sitenum=602) | [BOU 31,61](https://api.weather.gov/gridpoints/BOU/31,61) |

## Shared Transformer · Five-day trial

[Seasonal error explorer](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#seasons) · [Model registry](registry.json) · [Issued pairs](https://github.com/Justin-Daniels-G/public-data-lab/tree/headwaters-data/shadow/1.2)

Can a model learn runoff patterns across two watersheds, and does it benefit from a forecast of upcoming weather? I trained one [PyTorch encoder](paired.py) on 9,205 windows from Fort Collins and Golden through 2022. Each example includes ten daily input tokens with a site indicator and five outlook tokens. The model estimates five log-flow changes in one pass. During training I used historical station weather as a proxy for the outlook, randomly hiding the entire outlook in about half the examples. Actual forecasts have errors and can differ systematically from local readings.

**The new model is under evaluation.** For the historical test I hid the outlook on every date. The table uses the same eligible five-day windows for every model within each row. These evaluation periods have been inspected during development. The evidence for the effect of weather will come from forecasts issued prospectively.

| Site | Period | Issues | Last flow | Analogues | Shared encoder |
|---|---|---:|---:|---:|---:|
| Fort Collins | 2024–25 | 717 | 51.40 | 47.67 | **47.21** |
| Fort Collins | 2026 | 340 | 32.56 | **28.71** | 34.61 |
| Golden | 2024–25 | 706 | 29.88 | **19.45** | 21.43 |
| Golden | 2026 | 336 | 12.73 | **12.14** | 13.02 |

All errors are MAE in ft³/s. The shared model struggled in summer 2026 at Fort Collins, averaging 51.08 versus 29.93 for analogues across 82 issues. Each season uses the month of the first target, with December through February grouped as winter. Ten complete days of daily inputs are required, so some windows in the earlier regional study drop out. The incomplete December record and overlapping targets limit comparisons across periods.

### Operation and model controls

- [Daily inference](shadow.py) checks the weight digest, input snapshot, issue timestamps and target dates. It reuses the NWS outlook already collected for each basin. One pass hides the outlook and the other supplies it. The original analogue forecasts remain available independently.
- Each issue records both passes, the weather-informed analogue and persistence. All four use the same observed target pairs. The first-seen gauge record fixes the score. After 28 consecutive observed day-one targets, compare MAE across two adjacent 14-day blocks. GitHub Actions warns if the recent weather model error exceeds the corresponding persistence error by more than 10%. This tracks changes in forecast error and does not diagnose their cause.
- For an offline rebuild run `python paired.py` in a clean checkout. It regenerates the registry and weights. Inspect differences before release. To issue a local comparison, run `python shadow.py ../build/forecast` after the two ingestion commands. The scheduled job runs all three stages.
- Treat registered weights and dated issues as fixed. Use a new version and a separate archive for new weights. Before changing the default, compare matched prospective issues across seasons and review high-flow misses separately. No automatic promotion is enabled.

## Five-day regional experiment

The [history-only benchmark](comparison.json) freezes the search library at December 31, 2022. Every model in a row gets the same complete five-day targets, with observations ending two days before issue. Results are mean absolute error in ft³/s. Compare models **within a row** because the two gauges have different flow regimes.

| Site and targets | Issues | Last flow | 40 analogues | Ridge | Transformer |
|---|---:|---:|---:|---:|---:|
| Fort Collins 2024–25 | 720 | 51.21 | 47.50 | **43.00** | 50.64 |
| Fort Collins 2026 through Dec 30 | 346 | 32.19 | **28.43** | 30.67 | 30.44 |
| Golden 2024–25 | 712 | 29.88 | **19.39** | — | — |
| Golden 2026 through Dec 6 | 336 | 12.73 | **12.14** | — | — |

Ridge led in Fort Collins in 2024–25. The analogue model led in 2026. At Golden its advantage over repeating the last observation shrank to 4.7% in 2026. Missing winter readings shorten the Golden evaluation. The neural and ridge models are specific to Fort Collins. The original seven-day comparison below uses a different horizon and sample.

### What the weather input changes

- Each basin has its own library. The [algorithm](regional.py) compares season, recent flow and changes, snow water, temperature, thaw conditions and precipitation. It finds 40 similar dates and applies the median change in log flow at each lead. Only fully observed historical windows ending at or before the cutoff qualify. The live library grows with observations.
- The weather variant adds temperature and precipitation differences between those historical windows and the outlook captured at issue. Each pair uses the same library. Future observed weather never substitutes for an archived forecast. The table above establishes the comparison before adding forecasts. Live weather skill is still being measured.
- [NWS grid forecasts](https://www.weather.gov/documentation/services-web-api) are aggregated over five complete Denver calendar days. Temperature is weighted by time. Precipitation is apportioned by overlap with each reporting interval. Mountain point forecasts can miss storms elsewhere in the basin.
- Every issue archives the NWS update time and inputs, cutoff, code revision, source hash and three prediction curves. An incomplete, overlapping or stale NWS forecast withholds that basin's issue. A failure is reported after publishing other valid outputs. The score uses the first reading recorded for each target date. A repeat run preserves prior forecasts.

Run `python regional.py` for the frozen comparison and `python regional.py ../build/forecast/regional` to fetch new forecasts. The [daily workflow](../.github/workflows/headwaters.yml) runs the seven-day study first and reuses its Poudre input if available. To rebuild the embedded map, run [cartography.py](cartography.py) from an empty directory with ImageMagick's convert command installed. It projects [USGS NLDI](https://api.water.usgs.gov/docs/nldi/basin/) drainage polygons, upstream main channels and station coordinates into Web Mercator over [3DEP](https://www.usgs.gov/3d-elevation-program) hillshade. The scale is approximate at the center latitude. Map layers are cached in the standalone page.

### Experiment history

| First issue | Version | Change | Evidence |
|---|---|---|---|
| Jan 1, 2027 | 1.0 | Seven-day Poudre forecast and fixed baseline models | [Original forecast](https://github.com/Justin-Daniels-G/public-data-lab/blob/fca0699d6040c7604e93665caf01a74b35288965/issues/2027-01-01.json) |
| Jan 1, 2027 | 1.1 | Separate five-day paired weather trial across two watersheds | [First regional issues](https://github.com/Justin-Daniels-G/public-data-lab/tree/07b09bd058d1a9100d6a0859a88c67fe3851ee02/regional) |
| Jan 1, 2027 | 1.2 | Shared Transformer with paired weather inputs and seasonal evaluation | [First model issues](https://github.com/Justin-Daniels-G/public-data-lab/tree/330b17f69f10455be8243aa8ed0868fbc0946203/shadow/1.2) |
| Jan 1, 2027 | 1.3 | Three-river snow depletion trial and interval scoring | [First intervals](https://github.com/Justin-Daniels-G/public-data-lab/tree/01e637f869f72f91c43c96e9ac64a3bf0b08b3a6/runoff/1.3) |
| Jan 1, 2027 | 1.4 | Roaring Fork, boosted trees and adaptive ranges | [First four-river forecasts](https://github.com/Justin-Daniels-G/public-data-lab/tree/71e5d3f285e23493610c0bab4e4a80a1ddd03b20/runoff/1.4) |
| Jan 1, 2027 | 1.5 | Shared four-river Transformer versus local boosted trees | [First paired issues](https://github.com/Justin-Daniels-G/public-data-lab/tree/88ba331f3d7f841afcaeff81011a2cf17639caa5/pooled/1.5) |
| Jan 1, 2027 | 1.6 | Weather cross-attention and high-flow diagnostics | [First weather issues](https://github.com/Justin-Daniels-G/public-data-lab/tree/a06683ece19a6a52436894a696cfad30a37f7f15/weather/1.6) |

The primary comparison uses [seven daily controls](../studies/paired.md) from `trial/1.7` and two [morning forecasts](../studies/morning.md). The complete issued record is under `morning/1.0` on the headwaters-data branch. Only scheduled and manual runs can issue these forecasts. A push tests the code without creating comparison dates.

## Seven-day study · Cache la Poudre River

[Explore the forecast](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#river) · [Issued predictions](https://github.com/Justin-Daniels-G/public-data-lab/tree/headwaters-data/issues) · [Run history](https://github.com/Justin-Daniels-G/public-data-lab/actions/workflows/headwaters.yml) · [Latest JSON](https://raw.githubusercontent.com/Justin-Daniels-G/public-data-lab/headwaters-data/latest.json)

How well can a mountain snow station and a river gauge predict the next week in Fort Collins? Each morning, four forecasts enter a public archive. Two days after a target date, the next successful run checks the predictions against the first available daily mean. The archive begins January 1, 2027.

### What changed between validation and testing?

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

The unit tests include an offline replay that checks publication, repeat runs, delayed scoring and recovery from a feed failure. The first two Python checks use the frozen [reference CSVs](reference) only. The filenames identify the last year of each partition. The default model and runoff scripts use the revised calendar. Use the legacy=True argument to benchmark or study to reproduce the original comparison. Small numerical differences are possible across CPU runtimes. The daily job loads [fixed parameters](parameters.json) without pickle. Run `python freeze.py` only to intentionally regenerate the parameters and benchmark. Daily runs require network access. Keep the output directory between runs to retain the record.

To run the seven-day Poudre job in a container from this directory, use the repository root as the build context and a persistent volume.

```sh
docker build -t headwaters -f Dockerfile ..
docker run --rm -v headwaters-state:/data headwaters
```

The standalone [dashboard](index.html) embeds the first published issue for offline use and fetches the public latest issue over HTTPS when hosted. A saved issue is labeled explicitly.

### Public observations

- [USGS 06752260, Cache la Poudre River at Fort Collins](https://waterdata.usgs.gov/monitoring-location/06752260/) via the [Water Data API](https://api.waterdata.usgs.gov/). Daily mean discharge, parameter 00060, statistic 00003. Includes estimated and provisional observations subject to revision.
- [USDA NRCS Joe Wright, 551:CO:SNTL](https://wcc.sc.egov.usda.gov/nwcc/site?sitenum=551) via the [AWDB REST API](https://wcc.sc.egov.usda.gov/awdbRestApi/swagger-ui/index.html). WTEQ and PREC in inches, TAVG in °F. The snow comparison uses prior complete water years from October 2010 onward on matching calendar dates.

Independent research demonstration. Use official agency guidance for flood warnings, navigation and river safety.
