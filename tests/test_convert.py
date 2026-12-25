#!/usr/bin/env python3
"""The metadata tools/convert.py records is right, on tiny rasters.

Offline. Writes small Int16 GeoTIFFs and checks:

* a custom Albers CRS with no EPSG code (as Hawaii's) records a non-empty
  PROJJSON and no EPSG code;
* an extent in Alaska Albers (EPSG:3338) that crosses 180 degrees records a
  footprint cut at the antimeridian, no ring spanning the globe, and a bbox
  whose west edge is east of its east edge;
* the statistics from a value attribute table leave the -9999 fill out of
  the mean and count it in the valid percent;
* the dBase reader reads LANDFIRE's value attribute table layout.
"""
import struct
import sys
import tempfile
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import convert  # noqa: E402

HI_ALBERS = ("+proj=aea +lat_0=13 +lon_0=-157 +lat_1=8 +lat_2=18 +x_0=0 +y_0=0 "
             "+datum=NAD83 +units=m +no_defs")
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


def write_tif(path: Path, crs, transform, shape=(20, 30)) -> None:
    data = np.full(shape, -9999, np.int16)
    data[5:15, 5:25] = 101
    with rasterio.open(path, "w", driver="GTiff", height=shape[0], width=shape[1], count=1,
                       dtype="int16", crs=crs, transform=transform, nodata=-9999) as dst:
        dst.write(data, 1)


def write_dbf(path: Path, rows: list[tuple[int, int, str]]) -> None:
    fields = [(b"Value", b"N", 11), (b"Count", b"N", 19), (b"FBFM40", b"C", 20)]
    header_len = 32 + 32 * len(fields) + 1
    record_len = 1 + sum(f[2] for f in fields)
    out = bytearray(struct.pack("<BBBBIHH20x", 3, 126, 1, 1, len(rows), header_len, record_len))
    for name, ftype, flen in fields:
        out += struct.pack("<11sc4xB15x", name, ftype, flen)
    out += b"\r"
    for value, count, label in rows:
        out += b" " + str(value).rjust(11).encode() + str(count).rjust(19).encode() + \
            label.ljust(20).encode()
    out += b"\x1a"
    path.write_bytes(bytes(out))


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    hi = tmp / "hi.tif"
    write_tif(hi, HI_ALBERS, from_origin(-375135, 1028223, 30, 30))
    h = convert.header(hi)
    check(h["epsg"] is None, f"the custom Albers CRS got an EPSG code {h['epsg']}")
    check(isinstance(h["projjson"], dict) and h["projjson"].get("type"),
          "the custom Albers CRS recorded no PROJJSON")
    check(h["geometry"]["type"] == "Polygon", "a Hawaii-like footprint is not one polygon")
    check(h["bbox"][0] < h["bbox"][2], "a Hawaii-like bbox has west east of east")

    # 1,500 km of Alaska Albers around the Aleutians, crossing 180 degrees.
    ak = tmp / "ak.tif"
    write_tif(ak, "EPSG:3338", from_origin(-2600000, 1000000, 50000, 50000))
    h = convert.header(ak)
    geom = h["geometry"]
    check(geom["type"] == "MultiPolygon", f"the antimeridian footprint is a {geom['type']}")
    for poly in geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]:
        lons = [x for ring in poly for x, _ in ring]
        check(max(lons) - min(lons) < 180, "a footprint ring spans the globe")
    check(h["bbox"][0] > h["bbox"][2],
          f"the antimeridian bbox {h['bbox']} does not have west east of east")
    check(h["epsg"] == 3338, f"EPSG:3338 recorded as {h['epsg']}")

    rows = [{"Value": -9999, "Count": 50}, {"Value": 10, "Count": 30},
            {"Value": 20, "Count": 20}]
    st = convert.vat_statistics(rows)
    check(st["STATISTICS_MINIMUM"] == "10" and st["STATISTICS_MAXIMUM"] == "20",
          f"min and max include the fill: {st}")
    check(abs(float(st["STATISTICS_MEAN"]) - 14.0) < 1e-9, f"the mean is {st['STATISTICS_MEAN']}")
    check(abs(float(st["STATISTICS_STDDEV"]) - (0.6 * 16 + 0.4 * 36) ** 0.5) < 1e-9,
          f"the stddev is {st['STATISTICS_STDDEV']}")
    check(st["STATISTICS_VALID_PERCENT"] == "50.0000",
          f"the valid percent is {st['STATISTICS_VALID_PERCENT']}")

    dbf = tmp / "vat.dbf"
    write_dbf(dbf, [(-9999, 50, "Fill-NoData"), (101, 30, "GR1")])
    vat = convert.read_vat(dbf)
    check([(int(r["Value"]), int(r["Count"]), r["FBFM40"]) for r in vat]
          == [(-9999, 50, "Fill-NoData"), (101, 30, "GR1")], f"the dBase reader read {vat}")

if failures:
    print("\n".join(f"FAIL {f}" for f in failures))
    sys.exit(1)
print("conversion metadata ok")
