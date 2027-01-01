"""Rebuild the Colorado sample without network access. Python 3.11+."""
import argparse
import csv
import json
import os
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path
import re
import sqlite3
import tempfile
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
META = json.loads((DATA / "sources.json").read_text(encoding="utf-8"))
PERIOD = "2020-2024"
SCOPE = META["counties"]
HEADER = ["NAME", "B11001_001E", "B25064_001E", "state", "county"]
FILE_FIELDS = ["fips", "period", "subscribed_pct"]
SCHEMA = (ROOT / "sql/county.sql").read_text(encoding="utf-8")


def load():
    if META["period"] != PERIOD or len(SCOPE) != 16:
        raise ValueError("Unexpected snapshot period or county manifest")
    date.fromisoformat(META["retrieved"])
    with (DATA / "broadband.csv").open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != FILE_FIELDS:
            raise ValueError("Unexpected broadband header")
        rows = list(reader)
    return json.loads((DATA / "housing.json").read_text(encoding="utf-8")), rows


def county_code(state, county, number):
    """Validate each part before joining them so a shifted boundary cannot pass."""
    if (state != "08" or not isinstance(county, str)
            or not re.fullmatch(r"[0-9]{3}", county)):
        raise ValueError(f"Invalid ACS geography at row {number}")
    return state + county


def fetch_housing(key, opener=urlopen):
    """Optional live comparison. Keep the key out of logs and artifacts."""
    if not key:
        raise ValueError("Set CENSUS_API_KEY for the optional live comparison.")
    query = urlencode({"get": ",".join(HEADER[:3]), "for": "county:*",
                       "in": "state:08", "key": key}, safe=",:*")
    try:
        with opener("https://api.census.gov/data/2024/acs/acs5?" + query, timeout=25) as response:
            payload = json.load(response)
    except (OSError, ValueError):
        raise RuntimeError("Census request failed. Check key, connection and format.") from None
    if not isinstance(payload, list) or not payload or payload[0] != HEADER:
        raise ValueError("Unexpected ACS response")
    selected = [HEADER]
    for number, row in enumerate(payload[1:], start=2):
        if not isinstance(row, list) or len(row) != len(HEADER):
            raise ValueError(f"Unexpected ACS column count at row {number}")
        name, households, rent, state, county = row
        if county_code(state, county, number) not in SCOPE:
            continue
        if (not isinstance(name, str) or not isinstance(households, str)
                or not isinstance(rent, (str, type(None)))):
            raise ValueError(f"Invalid ACS field type at row {number}")
        selected.append(row)
    return selected


def compare_housing(snapshot, current, rates):
    """Compare validated values for the same counties, independent of row order."""
    def by_county(table):
        homes, _ = normalize(table, rates)
        return {code: {"households": hh, "rent": rent}
                for code, _, _, hh, rent in homes}

    old, new = by_county(snapshot), by_county(current)
    return [
        {"fips": code, "county": SCOPE[code]["name"], "field": field,
         "snapshot": old[code][field], "api": new[code][field]}
        for code in sorted(old)
        for field in ("households", "rent")
        if old[code][field] != new[code][field]
    ]


def valid_key(key, seen, source):
    if not re.fullmatch(r"08[0-9]{3}", key) or key not in SCOPE:
        raise ValueError(f"Invalid {source} county {key}")
    if key in seen:
        raise ValueError(f"Duplicate {source} FIPS {key}")
    seen.add(key)


def normalize(housing, broadband):
    if not housing or housing[0] != HEADER:
        raise ValueError("Unexpected housing header")
    homes, rates, seen_h, seen_b = [], [], set(), set()
    for number, (name, hh, rent, state, county) in enumerate(housing[1:], start=2):
        key = county_code(state, county, number)
        valid_key(key, seen_h, "housing")
        label = SCOPE[key]["name"]
        if name != label + " County, Colorado":
            raise ValueError(f"Name mismatch for {key}")
        if not hh or not hh.isdigit() or int(hh) <= 0:
            raise ValueError(f"Missing or invalid households for {key}")
        # No imputation. A published zero and an unavailable value are distinct.
        if rent in (None, "", "S", "N", "X", "-666666666", "-999999999"):
            rent = None
        elif not rent.isdigit():
            raise ValueError(f"Invalid rent for {key}")
        homes.append((key, label, PERIOD, int(hh), int(rent) if rent is not None else None))
    for r in broadband:
        if set(r) != set(FILE_FIELDS):
            raise ValueError("Unexpected broadband fields")
        key = r["fips"]
        valid_key(key, seen_b, "broadband")
        if r["period"] != PERIOD:
            raise ValueError(f"Wrong reference period for {key}")
        pct = r["subscribed_pct"] or ""
        if not re.fullmatch(r"[0-9]{1,3}(?:[.][0-9])?", pct) or float(pct) > 100:
            raise ValueError(f"Missing or invalid rate for {key}")
        rates.append((key, PERIOD, float(pct)))
    if seen_b != set(SCOPE) or seen_h != set(SCOPE):
        raise ValueError("Missing counties " + ", ".join(sorted((set(SCOPE)-seen_h) | (set(SCOPE)-seen_b))))
    return homes, rates


def reconcile(rows, homes, rates):
    """Check the SQL result against independent calculations on the input records."""
    if len(rows) != len(homes) or sum(r["households"] for r in rows) != sum(h[3] for h in homes):
        raise ValueError("Join changed coverage or household total")
    by_key = {(r["fips"], r["period"]): r for r in rows}
    if len(by_key) != len(rows):
        raise ValueError("Join produced duplicate county keys")
    subscriptions = {(code, period): rate for code, period, rate in rates}
    for code, label, period, hh, rent in homes:
        key = code, period
        if key not in by_key:
            raise ValueError(f"Missing joined county {code}")
        pct = subscriptions[key]
        # The source supplies tenths of a percent. Round half up in integer units.
        gap = 1000 - round(10 * pct)
        expected = dict(county=label, households=hh, rent=rent, subscribed_pct=pct,
                        gap_pct=gap / 10, gap_est=(hh * gap + 500) // 1000)
        for field, value in expected.items():
            if by_key[key][field] != value:
                raise ValueError(f"County mismatch for {code} in {field}")


def replay_swap(db, housing, rates, rows):
    """Show what a county swap does to the estimate without altering any table."""
    homes, subscriptions = normalize(housing, rates)
    sql = (ROOT / "sql/swapped_rates.sql").read_text(encoding="utf-8")
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        candidate = [dict(row) for row in conn.execute(sql)]
    try:
        reconcile(candidate, homes, subscriptions)
    except ValueError as error:
        if str(error) != "County mismatch for 08031 in subscribed_pct":
            raise
        return {"error": str(error), "county_count": len(candidate),
                "households": sum(r["households"] for r in candidate),
                "approved_gap": sum(r["gap_est"] for r in rows),
                "swapped_gap": sum(r["gap_est"] for r in candidate)}
    raise AssertionError("Swapped county rates passed reconciliation")


def publish(db, housing, broadband):
    """Build a sibling database and replace only after every check succeeds."""
    homes, rates = normalize(housing, broadband)
    db = Path(db)
    db.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=db.parent, suffix=".sqlite", delete=False) as tmp:
        staged = Path(tmp.name)
    try:
        conn = sqlite3.connect(staged)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys=ON")
            conn.executescript(SCHEMA)
            conn.executemany("INSERT INTO housing VALUES(?,?,?,?,?)", homes)
            conn.executemany("INSERT INTO broadband VALUES(?,?,?)", rates)
            rows = [dict(r) for r in conn.execute("SELECT * FROM county_gap ORDER BY fips")]
            reconcile(rows, homes, rates)
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("SQLite integrity failure")
            conn.commit()
        finally:
            conn.close()
        os.replace(staged, db)
        return rows
    finally:
        staged.unlink(missing_ok=True)


def replay(db, housing, rates, rows):
    """Prove that a rejected input leaves the approved database byte-identical."""
    key = "08031"
    duplicate = next(r for r in rates if r["fips"] == key)
    before = db.read_bytes()
    try:
        publish(db, housing, rates + [duplicate])
    except ValueError as e:
        if str(e) != "Duplicate broadband FIPS " + key:
            raise
        message = str(e)
    else:
        raise AssertionError("Duplicate input was accepted")
    if db.read_bytes() != before:
        raise AssertionError("Approved database changed after failed run")
    total = sum(r["households"] for r in rows)
    return {"error": message, "preserved": True, "approved_households": total,
            "unchecked_join_households": total + next(r["households"] for r in rows if r["fips"] == key)}


def build():
    housing, rates = load()
    db = ROOT / "build/approved.sqlite"
    rows = publish(db, housing, rates)
    report = dict(meta=META, rows=rows, replay=replay(db, housing, rates, rows),
                  swap=replay_swap(db, housing, rates, rows))
    encoded = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True)
    out = ROOT / "reports"
    out.mkdir(exist_ok=True)
    (out / "audit.json").write_text(encoded + "\n", encoding="utf-8")
    with (out / "counties.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    template = (ROOT / "web/template.html").read_text(encoding="utf-8")
    web = ROOT / "web"
    atlas = json.loads((web / "colorado.json").read_text(encoding="utf-8"))
    if len(atlas["paths"]) != 64 or any(row["fips"] not in atlas["paths"] for row in rows):
        raise ValueError("Missing county geometry")
    notice = (web / "US-ATLAS-LICENSE.txt").read_text(encoding="utf-8")
    html = template.replace("__DATA__", encoded.replace("<", r"\u003c"))
    html = html.replace("__ATLAS__", json.dumps(atlas, sort_keys=True))
    html = html.replace("__NOTICE__", notice.rstrip())
    (ROOT / "index.html").write_text(html, encoding="utf-8")
    print(len(rows), "approved counties.", report["replay"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare-api", action="store_true", help="Read-only comparison with 2024 ACS")
    if parser.parse_args().compare_api:
        print("This product uses the Census Bureau Data API but is not endorsed or certified by the Census Bureau.")
        housing, rates = load()
        try:
            current = fetch_housing(os.environ.get("CENSUS_API_KEY"))
            changed = compare_housing(housing, current, rates)
        except (ValueError, RuntimeError) as error:
            parser.exit(2, f"Comparison unavailable: {error}\n")
        print(json.dumps({"checked_at": datetime.now(timezone.utc).isoformat(),
                          "counties": len(SCOPE), "differences": changed}, indent=2))
        raise SystemExit(1 if changed else 0)
    build()
