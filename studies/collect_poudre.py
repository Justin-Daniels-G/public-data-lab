"""Rebuild supplementary research inputs in a new directory. Never touch live data."""
import csv
from datetime import date
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "headwaters"))
from feeds import get, join, flow_feed, csv_text, GAUGE, SNOTEL

DWR = "https://dwr.state.co.us/Rest/GET/api/v2/telemetrystations/telemetrytimeseriesday"
SNOW = "https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/data"


def history(year):
    start, end = date(year, 1, 1), date(year + 9, 12, 31)
    snow = get(SNOW, stationTriplets=SNOTEL, elements="WTEQ,PREC,TAVG",
               duration="DAILY", beginDate=start, endDate=end)
    return join(flow_feed(end, GAUGE, start), snow, end, start=start)


def upstream(year):
    report = get(DWR, abbrev="CLAFTCCO", parameter="DISCHRG",
                 startDate=f"01/01/{year}", endDate=f"12/31/{min(2026,year+9)}",
                 format="json", pageSize=5000)
    if report["PageCount"] != 1 or len(report["ResultList"]) != report["ResultCount"]:
        raise ValueError("Partial telemetry response")
    selected = {}
    for r in report["ResultList"]:
        if (r["abbrev"], r["parameter"], r["measUnit"]) != ("CLAFTCCO", "DISCHRG", "cfs"):
            raise ValueError("Unexpected station series")
        day = str(date.fromisoformat(r["measDate"][:10]))
        if day in selected:
            raise ValueError("Repeated station date")
        if (r["measValue"] is not None and r["measValue"] > 0 and r["measCount"] >= 80
                and r["flagA"] in (None, "O") and not (r["flagB"] or "").strip()):
            selected[day] = r["measValue"]
    return sorted(selected.items())


def morning(path):
    data = get("https://api.waterdata.usgs.gov/ogcapi/v1/collections/continuous/items",
               monitoring_location_id=GAUGE, parameter_code="00060",
               datetime="2024-06-05T06:00:00Z/2024-06-05T15:00:00Z", limit=500, f="json")
    measurements = []
    for item in data["features"]:
        p = item["properties"]
        if (p["monitoring_location_id"], p["parameter_code"], p["statistic_id"],
                p["unit_of_measure"]) != (GAUGE, "00060", "00011", "ft^3/s"):
            raise ValueError("Unexpected gauge or measurement")
        measurements.append((p["time"], float(p["value"]), p["last_modified"],
                             "|".join(p["qualifier"] or [])))
    with path.open("w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["utc", "cfs", "last_modified", "qualifier"])
        out.writerows(sorted(measurements))


def collect(folder):
    folder.mkdir(parents=True, exist_ok=False)
    morning(folder / "morning.csv")
    for year in (1980, 1990, 2000):
        rows = [row for row in history(year) if row[0] >= "1988-01-01"]
        (folder / f"poudre-{year}.csv").write_text(csv_text(rows))
    with (folder / "canyon.csv").open("w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["date", "cfs"])
        for year in (2010, 2020):
            out.writerows(upstream(year))


if __name__ == "__main__":
    collect(Path(sys.argv[1]))
