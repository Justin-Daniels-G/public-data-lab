# A rise that both models missed

[Interactive replay](https://justin-daniels-g.github.io/Justin-Daniels-G/#replay) · [Five-day study](../headwaters/pooled.py) · [Numbers for this example](poudre.json)

For a simulated issue on June 5, 2024, the last available Poudre daily mean was 115 ft³/s on June 3. The two-day reporting lag hid the climb to 404 on June 5. On June 8 the observed daily mean reached 987. For that date local boosted trees predicted 180 and the shared Transformer predicted 341. The gap suggests testing fresher inputs. It does not tell us what caused the rise.

I used the 90th percentile of available daily means from 2010–22 (542.3 ft³/s) as a research threshold. It has no flood or safety significance. Compare the largest of five predictions to the largest of five observed daily means. They can occur on different days.

Of 713 eligible 2024–25 windows, 702 started with a reading below the threshold. Thirteen of those reached it within the forecast horizon, clustered into two runs of consecutive issue dates. Neither model detected any of the 13. Trees flagged nine windows that stayed below it and the shared model flagged ten. The windows overlap. We need more distinct events to evaluate detection. These models estimate flows, not probabilities.

This is a retrospective diagnostic selected after inspecting the results. It uses archived measurements that may have been revised. It excludes the later weather experiment. [Prospective scores](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#monitor) come from forecasts archived before observations arrive.

## Follow-up studies

[Morning readings](morning.md) extend the comparison to within-day flow changes. The [timing audit](onsets.md) checks whether forecasts preceded a crossing. The [El Niño study](climate.md) tests whether seasonal climate information adds skill over five days.

[What helped catch rapid rises?](../studies/rises.md) In a ten-year Poudre replay, adding yesterday’s flow cut average error by 8.6%. The first release time of each reading still needs verification. [Explore the gauge record](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#rises).

- [Can lower average error hide more missed rises?](water-years.md) A ten-year comparison across four gauges explains why I kept local trees as the reference.
- [What was known on forecast day?](calendar.md) The two-day reporting delay changes which January forecasts qualify for historical comparisons.

## Reproduction

From the repository root with the Headwaters dependencies installed, run the following commands.

```sh
python studies/poudre_replay.py > /tmp/poudre-replay.json
diff -u studies/poudre.json /tmp/poudre-replay.json
```

The script uses the existing frozen shared weights, refits the local tree control and checks both overall errors against the pinned study. It prints the example rounded to whole ft³/s for display. It never writes to the live forecast archive.
