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


box = (*proj(-106.65, 39.43), *proj(-104.45, 41.31))
width = 670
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

    retrieve("terrain.jpg", url + urlencode(params))
    subprocess.run(["convert", "terrain.jpg", "-quality", "60", "dem.webp"], check=True)
    for gauge in ("06752260", "06719505"):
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
    terrain = base64.b64encode(open("dem.webp", "rb").read()).decode()
    out = f"""<svg class="relief" viewBox="0 0 670 752" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Front Range terrain. The Poudre drains east to Fort Collins. Clear Creek drains east to Golden.">
<rect width="670" height="752" fill="#ece7d8"/>
<image width="670" height="752" opacity=".74" style="mix-blend-mode:multiply" href="data:image/webp;base64,{terrain}"/>
<g fill="none" stroke="#fffcec" opacity=".58" stroke-width="1">"""
    for lon in [-106.5, -106, -105.5, -105, -104.5]:
        out += f'<path d="M{xy(lon,40)[0]} 0v752"/>'
    for lat in [39.5, 40, 40.5, 41]:
        out += f'<path d="M0 {xy(-106,lat)[1]}h670"/>'
    out += "</g>"
    for key, site, name, city, snow, st, nx, ny in [
        (
            "poudre",
            "06752260",
            "CACHE LA POUDRE",
            "Fort Collins",
            "Joe Wright",
            "551:CO:SNTL",
            360,
            140,
        ),
        (
            "clear",
            "06719505",
            "CLEAR CREEK",
            "Golden",
            "Loveland Basin",
            "602:CO:SNTL",
            323,
            538,
        ),
    ]:
        border, river = build(site)
        x, y = xy(*json.load(open(site))["features"][0]["geometry"]["coordinates"])
        meta = next(s for s in json.load(open("stations")) if s["stationTriplet"] == st)
        a, b = xy(meta["longitude"], meta["latitude"])
        out += f"""<g data-basin="{key}" class="basin">
 <path fill="currentColor" fill-opacity=".43" stroke="currentColor" stroke-width="3" d="{border}"/>
 <path fill="none" stroke="#e3ffff" stroke-width="6.5" stroke-linecap="round" d="{river}"/>
 <path fill="none" stroke="#145e79" stroke-width="3" stroke-linecap="round" d="{river}"/>
 <rect x="{nx-126}" y="{ny-26}" width="252" height="40" rx="3" fill="currentColor"/>
 <text x="{nx}" y="{ny}" fill="white" text-anchor="middle" font-weight="bold" font-size="21" letter-spacing="2">{name}</text>
 <path d="M{a} {b-14}l14 25h-28Z" stroke="white" stroke-width="4" fill="#a3431c"/>
 <circle cx="{x}" cy="{y}" r="11" fill="#103743" stroke="white" stroke-width="4"/>
 <g stroke="#fffced" stroke-width="6" stroke-linejoin="round" font-size="23" paint-order="stroke" font-weight="bold" fill="#103743">
 <text x="{a-15}" y="{b+8}" text-anchor="end">{snow}</text>
 <text x="{x+19}" y="{y+7}">{city}</text></g></g>"""
    out += """<g fill="#26424b"><path d="M612 42l-12 40 12-8 12 8Z"/><text x="612" y="32" text-anchor="middle" font-weight="bold" font-size="20">N</text>
<g stroke="#fffced" stroke-width="5" paint-order="stroke" font-size="19"><text x="32" y="40" style="letter-spacing:3px">FRONT RANGE</text>
<text x="31" y="709">25 km</text></g><path d="M33 718v9h90v-9" stroke="#103743" stroke-width="4" fill="none"/></g></svg>"""
    Path("basins.svg").write_text(out, encoding="utf-8")
