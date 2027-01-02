"""Daily public records, joined by reporting date, never by row position."""
import csv
import io
import json
import math
import time
from datetime import date, timedelta
from http.client import HTTPException
from urllib.parse import urlencode
from urllib.request import Request, urlopen

GAUGE = "USGS-06752260"
SNOTEL = "551:CO:SNTL"
START = date(2010, 1, 1)
DAY = timedelta(days=1)
FIELDS = ("date", "cfs", "swe_in", "temp_f", "precip_ytd_in", "status")


def get(url, *, _timeout=70, _delays=(2, 8), **params):
    """Use a per-socket timeout and one retry after each delay in seconds."""
    req = Request(url + ("?" + urlencode(params) if params else ""), headers={
        "User-Agent": "Headwaters/1.0 (github.com/Justin-Daniels-G/public-data-lab)"})
    for pause in (*_delays, None):
        try:
            with urlopen(req, timeout=_timeout) as response:
                return json.load(response)
        except (OSError, ValueError, HTTPException) as exc:
            if pause is None:
                if isinstance(exc, HTTPException):
                    raise OSError("Incomplete or invalid HTTP response") from exc
                raise
            time.sleep(pause)


def flow_feed(end, gauge, start=START, *, _timeout=70, _delays=(2, 8)):
    return get("https://api.waterdata.usgs.gov/ogcapi/v1/collections/daily/items",
               _timeout=_timeout, _delays=_delays,
               monitoring_location_id=gauge, parameter_code="00060", statistic_id="00003",
               datetime=f"{start}/{end}", limit=10000, f="json")


def download(end, gauge=GAUGE, station=SNOTEL):
    flow = flow_feed(end, gauge)
    snow = get("https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/data",
               stationTriplets=station, elements="WTEQ,PREC,TAVG", duration="DAILY",
               beginDate=START, endDate=end)
    return join(flow, snow, end, gauge, station)


def add(series, day, value, low, high):
    date.fromisoformat(day)
    if day in series:
        raise ValueError(f"Duplicate date {day}")
    if value is None:
        series[day] = None
    elif not math.isfinite(float(value)) or not low <= float(value) <= high:
        raise ValueError(f"Out of range on {day}")
    else:
        series[day] = float(value)


def readings(flow, gauge):
    if any(link["rel"] == "next" for link in flow["links"]):
        raise ValueError("Incomplete USGS response")
    river, status = {}, {}
    for f in flow["features"]:
        p = f["properties"]
        if (p["monitoring_location_id"], p["parameter_code"], p["statistic_id"],
                p["unit_of_measure"]) != (gauge, "00060", "00003", "ft^3/s"):
            raise ValueError("Unexpected USGS series")
        day = p["time"]
        add(river, day, p["value"], 0, 100000)
        status[day] = p["approval_status"]
    return river, status


def join(flow, snow, end, gauge=GAUGE, station=SNOTEL, *, start=START):
    river, status = readings(flow, gauge)
    weather = {}
    bounds = {"WTEQ": ("in", 0, 150), "TAVG": ("degF", -80, 120), "PREC": ("in", 0, 200)}
    if len(snow) != 1 or snow[0]["stationTriplet"] != station:
        raise ValueError("Unexpected SNOTEL site")
    for block in snow[0]["data"]:
        meta = block["stationElement"]
        code = meta["elementCode"]
        unit, lo, hi = bounds[code]
        if code in weather or meta["storedUnitCode"] != unit or meta["durationName"] != "DAILY":
            raise ValueError("Unexpected SNOTEL series")
        weather[code] = {}
        for row in block["values"]:
            add(weather[code], row["date"], row.get("value"), lo, hi)
    rows = []
    for i in range((end - start).days + 1):
        day = str(start + DAY * i)
        rows.append([day, river.get(day), *(weather[k].get(day) for k in bounds), status.get(day)])
    return rows


def csv_text(rows):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(FIELDS)
    writer.writerows(rows)
    return out.getvalue()


def read_csv(path):
    with path.open(encoding="utf-8") as f:
        return [[d, *(float(v) if v else None for v in values), s]
                for d, *values, s in list(csv.reader(f))[1:]]
