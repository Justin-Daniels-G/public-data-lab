# How much does a forecast improve on the last reading?

In a 2024–25 replay, local boosted trees reduced mean absolute error by **28–37%** at three gauges relative to repeating the last available flow. On the Poudre, the 10.9% estimated gain was less certain. The 95% range for repeat error minus tree error was −2.42 to 15.73 ft³/s, which includes zero. Ridge had the lowest error of the four original methods at Fort Collins. The tree and single Transformer estimates were close enough that the ranking is uncertain.

[Compare gauges and leads](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#results) · [Data](paired.json) · [Evaluation](paired_replay.py) · [Daily trial](../headwaters/field_trial.py)

| Gauge | Windows | Repeat | Ridge | Trees | Single Transformer | Transformer minus trees, 95% range |
|---|---:|---:|---:|---:|---:|---:|
| Poudre | 711 | 51.83 | 44.07 | 46.15 | 46.82 | −1.78 to 3.23 |
| Clear Creek | 696 | 29.74 | 20.51 | 18.83 | 19.00 | −4.45 to 4.94 |
| Eagle | 683 | 121.22 | 96.40 | 81.73 | 84.76 | −9.15 to 16.83 |
| Roaring Fork | 711 | 168.76 | 141.32 | 121.63 | 122.22 | −7.46 to 10.80 |

All values are in ft³/s. Each window contributes the average absolute error over its five leads. The models fit through 2022, with the [corrected calendar](calendar.md) allowing time for 2023 calibration. The first eligible 2024 target is January 3. Each gauge uses its own complete windows. The separate [original comparison](../headwaters/pooled.json) and the June replay retain the earlier dates.

The ranges use 4,000 paired resamples of nonoverlapping 30-day calendar blocks starting at the first eligible cutoff. Gaps stay in the calendar. Each draw weights valid windows equally. The data file includes 15- and 60-day alternatives. All four 30-day ranges include zero. That leaves uncertainty about the direction of the difference. These are pointwise estimates for fixed fits with relatively few blocks, overlapping targets and strong seasonal dependence.

[Morning readings](morning.md) extend the comparison to within-day flow changes. The [timing audit](onsets.md) checks whether forecasts preceded a crossing. The [El Niño study](climate.md) tests whether seasonal climate information adds skill over five days.

## Challengers

The same historical periods have been inspected repeatedly. Treat these results as exploratory. Each pair below gives the 2024–25 and 2026 mean absolute errors. The 2026 sample has no high-flow windows under the training-period threshold.

| Gauge | Trees | Five seeds | Half trees, half five seeds | Trees with yesterday’s flow |
|---|---:|---:|---:|---:|
| Poudre | 46.15 / 28.43 | 47.05 / 29.70 | 45.86 / 28.71 | 42.43 / 27.31 |
| Clear Creek | 18.83 / 10.96 | 18.96 / 13.39 | 17.83 / 11.56 | 16.32 / 9.61 |
| Eagle | 81.73 / 33.51 | 83.00 / 31.83 | 79.12 / 31.83 | 73.51 / 29.24 |
| Roaring Fork | 121.63 / 89.93 | 119.18 / 81.09 | 117.11 / 84.15 | 113.06 / 80.06 |

- **Fresh flow** adds log flow from the previous day and its change from two days earlier. Weather and snow inputs keep the original lag. Error fell 3.9–13.3% in all eight comparisons. The replay uses historical values, including later agency revisions. One Eagle window lacked the extra reading and used the original trees. Real delivery times remain a separate question.
- **Five seeds** averages flow predictions from seeds 1–5 with the original architecture. It improved on the archived single encoder in six comparisons. The **50/50 blend** improved on trees in six. The file also contains the single-encoder blend as a sensitivity check.
- **Rises** start below the gauge’s 2010–22 90th percentile and reach it during the forecast. Trees caught 30 of 75 crossing windows with 18 false alarms. Five seeds caught 44 with 21 false alarms. The blend caught 32 with 13 false alarms. Fresh flow caught 32 with 6 false alarms, but went from 11 hits to 10 on Eagle. The blend missed all 13 Poudre crossings. These windows overlap and can represent the same episode. No method is established for warnings.

## Prospective rules

Local trees remain the historical reference. The [primary forecast](morning.md) uses morning trees. The workflow saves these seven daily controls under v1.7 before assembling a single nine-method comparison. The existing v1.6 weather study retains its own dates. Push checks never create v1.7 history. Compare trees with persistence first, then evaluate ridge, the single encoder, the five-seed mean, its blend and fresh flow on identical targets. Score the fresh strategy including fallback days. Record how often it received the extra input.

The daily probe logs the previous seven days from USGS, including absent readings, request failures, retrieval timestamps, source modification times when present and revisions. The first successful retrieval bounds availability for this pipeline. It cannot identify the exact time USGS first released a reading. The new issue captures the poll, first observed value, forecast timestamp, input hash and model fingerprint. A missing previous-day reading falls back to trees. Missing or invalid base inputs withhold that issue. Never reconstruct a missed issue.

Use the same first eligible observations as the runoff archive through issue minus two days. Average errors within a target date before averaging dates and report leads separately. Display aggregate comparisons after 30 scored target dates per gauge. That threshold controls display only. Review independent runoff episodes, season coverage, peak bias and false alarms before any model change. A new model needs a new record.

## Reproduce

Install [the pinned dependencies](../headwaters/requirements.txt) with Python 3.12. From the repository root run:

```bash
python studies/paired_replay.py
python -m unittest discover -s headwaters
python -m unittest discover -s studies
```

The replay and daily trial both load the [fitted prior-day trees](../headwaters/fresh) and the checked-in encoders. The prior-day files contain the initial prediction, numeric splits and leaf values for each of five leads at each gauge. They use compressed JSON encoded as base64. All four files enter the trial fingerprint. A missing file or a mismatch stops issuance.

The [offline exporter](../headwaters/export_fresh.py) verifies each saved predictor against its fitted training predictions. It requires an empty output directory and never runs as part of a forecast. A refit on a different machine may produce different trees. Use the published files to reproduce v1.7. To study training variability, run `python headwaters/train_seeds.py` in a separate checkout. Refit weights can differ across hardware and software versions. Keep the issued series tied to its original files.
