# Does El Niño help forecast the next five days?

Adding NOAA’s Multivariate ENSO Index (MEI.v2) to the [morning model](morning.md) reduced five-day mean absolute error in **17 of 40 gauge-years**. The median change was a **0.08% increase** in error. The simpler model stays in the daily trial.

The [Colorado Climate Center](https://climate.colostate.edu/blog/index.php/2026/09/03/what-super-el-nino-means-for-colorado/) describes seasonal links between El Niño and precipitation in Colorado, especially in spring and fall. The association with peak snowpack varies by basin and is weak statewide. A broad seasonal influence could matter for runoff even when it adds little to a five-day model that already observes snow, rain, temperature and the river itself.

## Two tests on the same forecasts

I refit the morning trees each fall, then added one set of features at a time. All versions use the same 14,119 windows across water years 2017–26, with the same fallbacks when morning readings are missing. Each number below is the median percentage change in annual mean absolute error over ten water years. **Negative values mean lower error.**

| Gauge | ENSO | Years improved | Local 30-day trends | Years improved |
|---|---:|---:|---:|---:|
| Poudre | −0.14% | 6 | −0.88% | 7 |
| Clear Creek | −0.004% | 5 | −0.30% | 8 |
| Eagle | +0.40% | 2 | −0.10% | 5 |
| Roaring Fork | +0.18% | 4 | −0.34% | 6 |
| All 40 comparisons | +0.08% | 17 | −0.36% | 26 |

**El Niño and La Niña.** [NOAA PSL’s index](https://psl.noaa.gov/enso/mei/) combines tropical Pacific ocean and atmospheric conditions over overlapping two-month periods. I used the continuous value of the last pair ending before the previous calendar month. For example, a January issue uses October–November. This leaves a full month for publication. The [saved series](inputs/meiv2.data) comes from [NOAA PSL](https://psl.noaa.gov/enso/mei/data/meiv2.data) and can contain revisions. A lag is only a proxy for historical availability.

**Local trends.** The original features already include season, four- and ten-day changes in log flow, melt, recent precipitation and temperature. I tested deviations of log flow and snow water equivalent from their respective trailing 30-day means through the two-day cutoff. A series with fewer than 20 valid readings gets a zero deviation. The small improvement varied by year and did not justify another launch change.

These are retrospective checks. Ten years contain relatively few independent ENSO cycles. Nearby gauges share storms and the five-day windows overlap. The study tests the incremental value of these inputs at this horizon. It cannot establish how ENSO affects total seasonal runoff or how a future extreme event will unfold.

[Yearly errors](climate.csv) · [Code](climate.py) · [Base model](morning_years.py)

To reproduce the comparison with the pinned dependencies, run `python studies/climate.py > /tmp/climate.csv` from the repository root. The script checks the base forecast errors against [the saved replay](morning-years.csv).
