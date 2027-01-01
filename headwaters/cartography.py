"""Rebuild the regional map layer from NLDI flowlines, basins and 3DEP relief."""

from urllib.request import urlopen
from urllib.parse import urlencode
import math, json, base64, subprocess
from pathlib import Path


def proj(lon, lat):
    return (
        6378137 * math.radians(lon),
        6378137 * math.asinh(math.tan(math.radians(lat))),
    )


box = (*proj(-108.65, 38.74), *proj(-104.35, 41.33))
width = 760
height = round(width * (box[3] - box[1]) / (box[2] - box[0]))


def xy(lon, lat):
    x, y = proj(lon, lat)
    return (
        round((x - box[0]) * width / (box[2] - box[0]), 1),
        round((box[3] - y) * height / (box[3] - box[1]), 1),
    )


def retrieve(name, url):
    target = Path(name)
    if not target.exists():
        with urlopen(url, timeout=90) as response:
            content = response.read()
        target.write_bytes(content)


def collect():

    url = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage?"
    params = dict(
        bbox=",".join(map(str, box)),
        bboxSR=3857,
        imageSR=3857,
        size=f"{width},{height}",
        format="jpg",
        f="image",
        renderingRule=json.dumps({"rasterFunction": "Hillshade Gray"}),
    )

    retrieve("range4.jpg", url + urlencode(params))
    subprocess.run(
        ["convert", "range4.jpg", "-quality", "43", "range4.webp"], check=True
    )
    for gauge in ("06752260", "06719505", "09070000", "09085000"):
        root = "https://api.water.usgs.gov/nldi/linked-data/nwissite/USGS-" + gauge
        retrieve(gauge + "basin", root + "/basin")
        retrieve(gauge + "line", root + "/navigation/UM/flowlines?distance=250")
        retrieve(
            gauge,
            "https://api.waterdata.usgs.gov/ogcapi/v1/collections/daily/items?monitoring_location_id=USGS-"
            + gauge
            + "&parameter_code=00060&statistic_id=00003&datetime=2026-12-30&limit=1&f=json",
        )
    retrieve(
        "stations",
        "https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/stations?stationTriplets=*:CO:SNTL",
    )


def line(coords):
    pts = []
    for point in coords:
        x, y = xy(*point[:2])
        p = round(x), round(y)
        if not pts or pts[-1] != p:
            pts.append(p)
    return "M" + " ".join(str(x) + "," + str(y) for x, y in pts)


def build(key):
    def features(part):
        return json.load(open(key + part))["features"]

    border = line(features("basin")[0]["geometry"]["coordinates"][0]) + "Z"
    stream = "".join(line(f["geometry"]["coordinates"]) for f in features("line"))
    return border, stream


if __name__ == "__main__":
    collect()
    terrain = base64.b64encode(open("range4.webp", "rb").read()).decode()
    out = f"""<svg class="relief" viewBox="0 0 760 598" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Colorado terrain. The Roaring Fork flows to Glenwood Springs. The Eagle drains west toward Gypsum. The Poudre drains east to Fort Collins. Clear Creek drains east to Golden.">
<rect width="760" height="598" fill="#ece7d8"/>
<image width="760" height="598" opacity=".74" style="mix-blend-mode:multiply" href="data:image/webp;base64,{terrain}"/>
<g fill="none" stroke="#fffcec" opacity=".58" stroke-width="1">"""
    for lon in [-108.5, -108, -107.5, -107, -106.5, -106, -105.5, -105, -104.5]:
        out += f'<path d="M{xy(lon,40)[0]} 0v598"/>'
    for lat in [39, 39.5, 40, 40.5, 41]:
        out += f'<path d="M0 {xy(-106,lat)[1]}h760"/>'
    out += "</g>"
    for key, site, name, city, snow, st, nx, ny in [
        (
            "poudre",
            "06752260",
            "CACHE LA POUDRE",
            "Fort Collins",
            "Joe Wright",
            "551:CO:SNTL",
            550,
            83,
        ),
        (
            "clear",
            "06719505",
            "CLEAR CREEK",
            "Golden",
            "Loveland Basin",
            "602:CO:SNTL",
            586,
            302,
        ),
        (
            "eagle",
            "09070000",
            "EAGLE RIVER",
            "Gypsum",
            "Vail Mountain",
            "842:CO:SNTL",
            283,
            302,
        ),
        (
            "roaring",
            "09085000",
            "ROARING FORK",
            "Glenwood Springs",
            "Schofield Pass",
            "737:CO:SNTL",
            139,
            490,
        ),
    ]:
        border, river = build(site)
        x, y = xy(*json.load(open(site))["features"][0]["geometry"]["coordinates"])
        meta = next(s for s in json.load(open("stations")) if s["stationTriplet"] == st)
        a, b = xy(meta["longitude"], meta["latitude"])
        tx, ty = {
            "poudre": (398, 196),
            "clear": (578, 464),
            "eagle": (454, 517),
            "roaring": (275, 575),
        }[key]
        cityx = {"poudre": 649, "clear": 622, "eagle": 230, "roaring": 30}[key]
        cityy = {"poudre": 180, "clear": 373, "eagle": 373, "roaring": 420}[key]
        out += f"""<g data-basin="{key}" class="basin">
 <path fill="currentColor" fill-opacity=".43" stroke="currentColor" stroke-width="3" d="{border}"/>
 <path fill="none" stroke="#e3ffff" stroke-width="6.5" stroke-linecap="round" d="{river}"/>
 <path fill="none" stroke="#145e79" stroke-width="3" stroke-linecap="round" d="{river}"/>
 <rect x="{nx-126}" y="{ny-26}" width="252" height="40" rx="3" fill="currentColor"/>
 <text x="{nx}" y="{ny}" fill="white" text-anchor="middle" font-weight="bold" font-size="21" letter-spacing="2">{name}</text>
 <path d="M{a} {b-14}l14 25h-28Z" stroke="white" stroke-width="4" fill="#a3431c"/>
 <circle cx="{x}" cy="{y}" r="11" fill="#103743" stroke="white" stroke-width="4"/>
 <g stroke="#fffced" stroke-width="6" stroke-linejoin="round" font-size="20" paint-order="stroke" font-weight="bold" fill="#103743">
 <path d="M{a} {b+12}L{tx} {ty-16}" stroke-width="1.7" stroke="#7a3e25" fill="none" opacity="{int(key!='poudre')}"/>
 <text x="{tx}" y="{ty}" text-anchor="middle">{snow}</text>
 <text x="{cityx}" y="{cityy}">{city}</text></g></g>"""
    out += """<g fill="#26424b"><path d="M722 42l-12 40 12-8 12 8Z"/><text x="722" y="32" text-anchor="middle" font-weight="bold" font-size="20">N</text>
<g stroke="#fffced" stroke-width="5" paint-order="stroke" font-size="19"><text x="32" y="40" style="letter-spacing:3px">COLORADO</text>
<text x="650" y="545">25 km</text></g><path d="M650 554v9h52v-9" stroke="#103743" stroke-width="4" fill="none"/></g></svg>"""
    Path("basins.svg").write_text(out, encoding="utf-8")
