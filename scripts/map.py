"""Extract Colorado from a local copy of Vega's us-10m.json using only Python."""
import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "https://github.com/vega/vega-datasets/blob/a735a05fc80c88d30a3deed8496cd4e18025103c/data/us-10m.json"


def project(lon, lat):
    # Local equirectangular projection, true scale along 39° N.
    x = (lon + 109.05) * 88 + 21
    y = (41 - lat) * 88 / math.cos(math.radians(39)) + 18
    return round(x, 1), round(y, 1)


def paths(topology):
    transform = topology["transform"]

    def expand(ref):
        # Each arc starts at the origin. A complemented index reverses traversal.
        x = y = 0
        points = []
        for dx, dy in topology["arcs"][ref if ref >= 0 else ~ref]:
            x += dx
            y += dy
            coords = [v * scale + offset for v, scale, offset in
                      zip((x, y), transform["scale"], transform["translate"])]
            points.append(project(*coords))
        return points if ref >= 0 else points[::-1]

    result = {}
    for county in topology["objects"]["counties"]["geometries"]:
        key = str(county["id"]).zfill(5)
        if not key.startswith("08"):
            continue
        shape = county["arcs"]
        polygons = shape if county["type"] == "MultiPolygon" else [shape]
        path = ""
        for polygon in polygons:
            for ring in polygon:
                coords = []
                for ref in ring:
                    arc = expand(ref)
                    if coords and coords[-1] != arc[0]:
                        raise ValueError(f"Broken arc in {key}")
                    coords.extend(arc[1:] if coords else arc)
                if coords[0] != coords[-1]:
                    raise ValueError(f"Open ring in {key}")
                path += "M" + " ".join("%g,%g" % pt for pt in coords[:-1]) + "Z"
        result[key] = path
    if len(result) != 64:
        raise ValueError("Expected 64 Colorado counties")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("topology", type=Path, help=SOURCE)
    data = json.loads(parser.parse_args().topology.read_text(encoding="utf-8"))
    output = dict(source=SOURCE, paths=paths(data))
    (ROOT / "web/colorado.json").write_text(
        json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
