"""One archived NOAA cycle. Python 3.12, numpy and h5py. No live forecast changes."""
import csv
import io
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from time import sleep
from urllib.request import Request, urlopen

import h5py
import numpy as np

GAUGES = {"poudre": ("06752260", 2900003), "clear": ("06719505", 2885178),
          "eagle": ("09070000", 1320238), "roaring": ("09085000", 1324997)}
CYCLE = datetime(2024, 6, 5, tzinfo=timezone.utc)
DEADLINE = CYCLE + timedelta(hours=15)
BUCKET = "national-water-model"
PREFIX = "nwm.20240605/medium_range_mem1/nwm.t00z.medium_range.channel_rt_1."


def fetch(request):
    for retry in range(3):
        try:
            with urlopen(request, timeout=50) as response:
                return response.read()
        except OSError:
            if retry == 2:
                raise
            sleep(2 ** retry)


def check_gauges():
    for site, (number, reach) in GAUGES.items():
        station = json.loads(fetch("https://api.water.noaa.gov/nwps/v1/gauges/" + number))
        if station["usgsId"] != number or int(station["reachId"]) != reach:
            raise ValueError(f"Recheck reach at {site}")


def hourly(item):
    lead, obj = item
    utc = CYCLE + timedelta(hours=lead)
    created = datetime.fromisoformat(obj["timeCreated"])
    if not CYCLE <= created <= DEADLINE:
        raise ValueError("Missing timely archived object")
    url = f"https://storage.googleapis.com/{BUCKET}/{obj['name']}?generation={obj['generation']}"
    # The feature and flow chunks are near the start of each CONUS NetCDF.
    # Supply the logical length without downloading unrelated velocity/runoff data.
    part = fetch(Request(url, headers={"Range": "bytes=0-3145727"}))
    file = io.BytesIO(part)
    file.truncate(int(obj["size"]))
    file.seek(int(obj["size"])-1)
    file.write(b"\0")
    file.seek(0)
    with h5py.File(file, "r") as f:
        for key, stamp in [("model_initialization_time", CYCLE), ("model_output_valid_time", utc)]:
            if f.attrs[key].decode() != stamp.strftime("%Y-%m-%d_%H:%M:%S"):
                raise ValueError("Unexpected forecast time")
        for key in ("feature_id", "streamflow"):
            ds = f[key]
            chunk = ds.id.get_chunk_info(0)
            if ds.id.get_num_chunks() != 1 or chunk.byte_offset + chunk.size > len(part):
                raise ValueError("Unexpected chunk layout")
        ids = f["feature_id"][:]
        data = f["streamflow"]
        if data.attrs["units"] != b"m3 s-1":
            raise ValueError("Unexpected flow units")
        raw = data[:]
        row = dict(lead=lead, valid_utc=utc.isoformat(), uploaded=obj["timeCreated"],
                   generation=obj["generation"])
        for site, (_, reach) in GAUGES.items():
            i, = np.flatnonzero(ids == reach)
            low, high = data.attrs["valid_range"]
            if not low <= raw[i] <= high:
                raise ValueError("Invalid flow")
            value = float(raw[i]) * float(data.attrs["scale_factor"][0]) + float(data.attrs["add_offset"][0])
            row[site] = round(value / .3048**3, 4)
        return row


def replay():
    check_gauges()
    listing = json.loads(fetch(f"https://storage.googleapis.com/storage/v1/b/{BUCKET}/o?prefix={PREFIX}&maxResults=300"))
    objects = {o["name"]: o for o in listing["items"]}
    # Five Mountain daylight days, hourly samples at 00 through 23 local time.
    work = [(h, objects[f"{PREFIX}f{h:03d}.conus.nc"]) for h in range(30, 150)]
    with ThreadPoolExecutor(3) as pool:
        return list(pool.map(hourly, work))


if __name__ == "__main__":
    rows = replay()
    out = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    out.writeheader()
    out.writerows(rows)
