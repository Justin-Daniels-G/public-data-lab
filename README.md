# Headwaters · Colorado river forecasts

In a [ten-year replay](studies/morning.md), adding morning river readings lowered five-day mean absolute error by a median **10%** versus trees using yesterday’s daily mean. The improvement held in all 40 gauge-years. The model still missed the size of a Poudre surge. The [timing audit](studies/onsets.md) and [El Niño study](studies/climate.md) show where the evidence is weaker.

In a 2024–25 replay across four Colorado gauges, boosted trees cut five-day mean absolute error by **28–37%** at three gauges compared with repeating the last available daily flow. The Poudre showed a smaller, less certain 10.9% gain. Ridge had lower error than trees at Fort Collins. The differences between trees and a single shared Transformer were uncertain at every gauge.

[Compare the results](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#results) · [Explore the map](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html) · [Forecast log](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#monitor) · [Replay a missed rise](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#rises) · [Colorado broadband](#colorado-broadband-subscriptions)

The [paired replay](studies/paired.md) uses 2,801 overlapping windows and accounts for the two-day reporting delay. The [daily forecast](headwaters) uses morning trees as the primary model and scores eight alternatives on the same dates. If the morning readings are incomplete, it falls back to yesterday’s model, then to the original trees. The weather study retains its earlier record. The [seven-day Poudre record](https://justin-daniels-g.github.io/Justin-Daniels-G/headwaters.html#record) covers a different horizon.

## Colorado broadband subscriptions

**[Open live demo](https://justin-daniels-g.github.io/Justin-Daniels-G/broadband.html)** · [Download interactive HTML](https://github.com/Justin-Daniels-G/public-data-lab/raw/refs/heads/main/index.html) · [Download source and tests](https://github.com/Justin-Daniels-G/public-data-lab/archive/refs/heads/main.zip)

**Which county leads by percentage, and which leads by count?** This analysis uses public Census Bureau estimates for 16 Colorado counties. The [SQL query](sql/example.sql) ranks the share and estimated number of households without a broadband subscription, preserving ties.

Denver moves from a tie for ninth by share to first by count. Fremont moves from first to eleventh. The query’s `rank_gain_by_count` column shows these shifts as +8 and −10. The two rankings answer different questions about the same period. A higher count can help prioritize the number of households reached, while a higher share points to a more widespread gap within a county.

![Fremont leads on share at 14.6%. Denver leads on estimated count at 23,815 households.](results.svg)

Open the live demo or the downloaded HTML file. Choose **Share** to compare percentages by shading or **Households** to compare counts by circle area. Select a county on the map or in the ranked list to see the calculation and both ranks. Gray areas lie outside the sample. The dashboard contains a fixed snapshot, so it works without a server, Python or an API key.

| Selected county | Households | Broadband subscription | Gap share | Estimated households without a subscription |
|---|---:|---:|---:|---:|
| [Fremont](https://www.census.gov/quickfacts/fact/table/fremontcountycolorado/AGE135224) | 17,976 | 85.4% | 14.6% | 2,624 |
| [Denver](https://www.census.gov/quickfacts/fact/table/denvercountycolorado/EDU635224) | 335,428 | 92.9% | 7.1% | 23,815 |

Fremont has the largest share in the sample. Denver has the largest estimated count because its household population is much larger. Subscription estimates alone cannot explain the gap or establish where service is available.

## How stable are those ranks?

[Choose Households and change the rate range](https://justin-daniels-g.github.io/Justin-Daniels-G/broadband.html#profile). Denver’s gap estimate spans **23,648 to 23,983 households** if its displayed subscription rate was rounded to the nearest tenth of a percentage point. That alone leaves Denver first by count. If every county’s rate could move independently by two points, Denver could rank first through third.

I hold household totals fixed and allow each gap share to move up or down, bounded by 0% and 100%. For the best possible rank I raise the selected county and lower all others. For the worst I reverse the changes. Counts round to whole households and only strictly larger values outrank a county. These are sensitivity tests. The QuickFacts extract contains no survey margins of error, so it cannot support confidence intervals or significance claims.

## What the join checks catch

The [Python loader](lab.py) checks each county against both input files before replacing the SQLite database. Try **Swap two counties’ rates** in the demo to see why the county key matters.

| Test | Rows | Total households | Estimated households without a subscription | Outcome |
|---|---:|---:|---:|---|
| Correct join | 16 | 1,847,467 | 115,036 | Accepted |
| Deliberately swapped rates | 16 | 1,847,467 | 138,845 | Rejected |

The [faulty query](sql/swapped_rates.sql) gives Denver the rate for Fremont and vice versa. Both counties still appear once. Denver’s larger population makes the mistake asymmetric, inflating the sample estimate by **23,809 households**. The dashboard replays a read-only test. The source records stay intact.

Python matches each output row to the normalized inputs by county code and period. It recomputes the count using integer arithmetic and compares each field with the SQL result. A [regression test](tests/test_lab.py) also runs the bad join during a refresh and verifies that the previous database survives unchanged. These checks catch a bad join. They cannot detect an incorrect value already labeled with the right county in the source.

## Reproduce locally

Python 3.11+ with the standard library. On Windows, run these commands from the project folder. On macOS or Linux substitute python3 for py.

```powershell
py lab.py
py -m unittest discover -s tests -v
py -c "import sqlite3, pathlib; db=sqlite3.connect('build/approved.sqlite'); print(db.execute(pathlib.Path('sql/example.sql').read_text()).fetchall())"
```

1. The offline loader reads [housing.json](data/housing.json), a local reconstruction of the ACS API layout, and [broadband.csv](data/broadband.csv), a separate extract. Both are transcribed from the same public QuickFacts release.
2. The pipeline checks the declared release period, expected fields, county identities, exact sample coverage, duplicate keys, accepted values and missing information. The [manifest](data/sources.json) defines the comparison set and links to each original table. Source dates come from the manifest. A structurally identical file with a falsely labeled period cannot be detected from values alone.
3. SQLite builds the [county_gap view](sql/county.sql) in a temporary database. A one-to-one join must retain all 16 rows and the sum of 1,847,467 households. The process closes and replaces the prior database only after validation succeeds. That replacement covers the database. HTML and CSV exports can be regenerated separately by rerunning the script.
4. The build deliberately resubmits a duplicate Denver record. The key check blocks it. The script verifies the approved database is byte-for-byte unchanged. Without the guard, a simple join would inflate the household sum by 335,428. A separate test breaks the SQL join to exercise rollback after staging.
5. Review the [audit evidence](reports/audit.json), [county output](reports/counties.csv), and [ranking query](sql/example.sql). The dashboard replays the evidence. Running the script performs the actual test.

## County map

The [boundary file](https://github.com/vega/vega-datasets/blob/a735a05fc80c88d30a3deed8496cd4e18025103c/data/us-10m.json) comes from Vega Datasets and uses Census Bureau geography distributed through [US Atlas](https://github.com/topojson/us-atlas). The map includes the [ISC notice](web/US-ATLAS-LICENSE.txt). County outlines are generalized for display. The period label describes the household estimates.

The dashboard joins the 16 estimates to [64 county shapes](web/colorado.json) by five-digit FIPS code. Markers sit at points inside the counties chosen for label placement. Only circle area represents household count. The positions do not indicate individual households or coverage locations.

The normal build uses the bundled shapes. To regenerate them, save the linked boundary file locally as `us-10m.json`, then run `python scripts/map.py us-10m.json` followed by `python lab.py`. The converter decodes shared TopoJSON arcs, selects Colorado and projects them onto a local equirectangular grid with a standard parallel of 39° N.

## Sources and interpretation

U.S. Census Bureau, [QuickFacts](https://www.census.gov/quickfacts/), 2020–2024 American Community Survey five-year measures. Retrieved December 30, 2026. Original figures are public Census statistics. See the [Bureau’s public-use and citation guidance](https://www.census.gov/about/policies/citation.html). All derived measures, selection choices and interpretations are the author's own. This sample includes 16 selected Colorado counties and does not represent the entire state.

| Field | Meaning |
|---|---|
| fips | Five-character county identifier. Import as text to preserve the Colorado prefix 08. |
| period | Common five-year reference period. These figures are neither a 2024 point estimate nor a current service quote. |
| households | Estimated number of households. Missing or nonpositive counts block release. |
| subscribed_pct | Published percentage of households with a broadband Internet subscription. This may include mobile service. A missing rate blocks release. |
| rent | Median monthly gross rent in dollars, used for context. The renter population differs from all households. Recognized unavailable rent values become SQL NULL. |
| gap_pct | 100 minus the published percentage, at one decimal place. |
| gap_est | Household count multiplied by the gap share, rounded to a whole household. |

The published percentages are rounded. Ranking nearby estimates can be unstable, and margins of error are absent from this demo. The calculated counts are approximations. The percentages cannot establish why a household lacks a subscription, and rents cannot be used to infer causality.

## Optional API comparison

> This product uses the Census Bureau Data API but is not endorsed or certified by the Census Bureau.

For a read-only check, supply a [Census API key](https://www.census.gov/data/developers/guidance/api-user-guide.API_Key.html) through the CENSUS_API_KEY environment variable and run `py lab.py --compare-api`. No key belongs in the repository. The client requests [2024 ACS five-year data](https://api.census.gov/data/2024/acs/acs5.html) for Colorado counties, selecting household totals (B11001_001E) and median gross rent (B25064_001E). It compares those fields for the selected counties, reports differences and exits with a nonzero status on mismatch. It never rewrites the public snapshot.

The comparison validates the response before reporting differences. A changed field includes the county, its FIPS code, the measure and both values. Row order does not matter. Recognized missing rent codes become JSON null, which stays distinct from zero.

| Exit code | Meaning |
|---|---|
| 0 | All selected household and rent values match. |
| 1 | Both inputs validated and at least one value differs. Review the field-level differences. |
| 2 | The comparison could not run or validate. Check credentials, response format and county coverage. |

The connector has been tested with simulated responses only. Live API parity has not been established. The broadband input remains a pinned file. For a new release, recheck all measures and periods together, retain the old version, and review changed results before updating the benchmark.

## Next experiment

Add ACS margins of error and compare the published rounded percentages with a direct subscription count. Preserve both measures to show where the rounding difference matters.

Run `python scripts/figure.py` after rebuilding the report to refresh the chart above.

Justin Gallegos · Public Data Lab
