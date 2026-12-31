# Public Data Lab · Colorado broadband subscriptions

**[Open live demo](https://justin-daniels-g.github.io/Justin-Daniels-G/broadband.html)** · [Download interactive HTML](https://github.com/Justin-Daniels-G/public-data-lab/raw/refs/heads/main/index.html) · [Download source and tests](https://github.com/Justin-Daniels-G/public-data-lab/archive/refs/heads/main.zip)

**Where should broadband outreach start?** Among 16 Colorado counties, Fremont had the highest share of households without a subscription. Denver had the largest estimated count. The [SQL query](sql/example.sql) ranks both measures and preserves ties.

![Fremont leads on share at 14.6%. Denver leads on estimated count at 23,815 households.](results.svg)

Open the live demo or the downloaded HTML file. Switch between **Share** and **Households**, inspect any of the 16 counties and select **Replay a duplicate row**. The dashboard contains a fixed snapshot, so it works without a server, Python or an API key.

| Selected county | Households | Broadband subscription | Gap share | Estimated households without a subscription |
|---|---:|---:|---:|---:|
| [Fremont](https://www.census.gov/quickfacts/fact/table/fremontcountycolorado/AGE135224) | 17,976 | 85.4% | 14.6% | 2,624 |
| [Denver](https://www.census.gov/quickfacts/fact/table/denvercountycolorado/EDU635224) | 335,428 | 92.9% | 7.1% | 23,815 |

Fremont has the largest estimated share in this sample. Denver has the largest estimated number. Exploring participation barriers might start with Fremont. Estimating the scale of a broad outreach effort might start with Denver. These data alone cannot identify eligible customers, distinguish price from access barriers or measure infrastructure coverage.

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

For a read-only check, supply a [Census API key](https://www.census.gov/data/developers/guidance/api-user-guide.API_Key.html) through the CENSUS_API_KEY environment variable and run `py lab.py --compare-api`. No key belongs in the repository. The client requests [2024 ACS five-year data](https://api.census.gov/data/2024/acs/acs5.html) for Colorado counties, selecting household totals (B11001_001E) and median gross rent (B25064_001E). It compares those fields for the selected counties, reports differences and exits with a nonzero status on mismatch. It never rewrites the public snapshot.

The connector has been tested with simulated responses only. Live API parity has not been established. The broadband input remains a pinned file. For a new release, recheck all measures and periods together, retain the old version, and review changed results before updating the benchmark.

## Next experiment

Add ACS margins of error and compare the published rounded percentages with a direct subscription count. Preserve both measures to show where the rounding difference matters.

Run `python scripts/figure.py` after rebuilding the report to refresh the chart above.

Justin Gallegos · Public Data Lab 1.0
