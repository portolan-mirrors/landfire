"""Convert LANDFIRE zips into the files this mirror hosts, and record them.

Runs on a machine with GDAL, disk and time (the maintainer's VM), not in CI:
a CONUS zip is up to 9 GB and its GeoTIFF needs twice that again on disk.

For each layer and region it:

1. downloads the zip from landfire.gov (or reuses a local copy) and checks it
   against the MD5 that the download page lists for it;
2. extracts the GeoTIFF, its value attribute table (``.tif.vat.dbf``), the
   attribute CSV and the FGDC metadata XML;
3. writes a Cloud Optimized GeoTIFF with ``gdal_translate -of COG``: the same
   Int16 pixel values (DEFLATE, horizontal predictor, 512 px tiles, nearest-
   neighbour internal overviews, band statistics over the mapped cells,
   computed exactly from the value attribute table). The one possible change
   is the nodata tag (see ``nodata_for``): the CONUS and Hawaii GeoTIFFs
   declare 32767, but the cells outside the mapped area hold -9999
   ("Fill-NoData" in the attribute table), so their COGs declare -9999 (and
   write it in the few tiles missing from the source, which read as 32767). The
   Alaska GeoTIFFs declare -32768, the value their outside cells hold, and
   their attribute tables leave those cells out; the COG keeps -32768;
4. proves the conversion lossless: GDAL's band checksum of the COG equals
   that of the source GeoTIFF or, where missing source tiles became nodata,
   every value's cell count in the COG equals the attribute table's;
5. copies the attribute CSV and the FGDC XML byte for byte, and writes the
   value attribute table (the classes present in the region, with pixel
   counts, joined to the CSV's columns) as Parquet;
6. records sizes, MD5s, the raster header and the class table in
   ``work/state/state.json`` under ``items["<layer>/<region>"]``.

    python tools/convert.py                       # every layer and region
    python tools/convert.py --only fbfm40/hi      # one item
    python tools/convert.py --zips /scratch/zips  # where zips are kept

The COGs and tables go to ``data_dir`` (catalog.publish.yaml), laid out as
they are published: ``<layer>/<layer>-<region>/LF2025_<CODE>_<REGION>.tif``, the folder of
its item.
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import upstream  # noqa: E402
from publish import load_config  # noqa: E402

STATE_FILE = ROOT / "work" / "state" / "state.json"
FILL = -9999
UPSTREAM_NODATA = 32767
ALASKA_NODATA = -32768


def md5_file(path: Path) -> str:
    digest = hashlib.md5()  # noqa: S324 - a checksum, not a security use
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 22), b""):
            digest.update(chunk)
    return digest.hexdigest()


def data_dir() -> Path:
    config = load_config()
    if not config.get("data_dir"):
        raise SystemExit("catalog.publish.yaml sets no data_dir")
    return (ROOT / config["data_dir"]).resolve()


def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text())
    return {"items": {}}


@contextlib.contextmanager
def state_lock():
    """Serialize read-modify-write of the state between concurrent runs."""
    import fcntl
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(STATE_FILE.with_suffix(".lock"), "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def update_state(section: str, key: str, value) -> None:
    """Set ``state[section][key]`` under the lock, re-reading the state first."""
    with state_lock():
        state = load_state()
        state.setdefault(section, {})[key] = value
        save_state(state)


def save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n")
    tmp.replace(STATE_FILE)


def download(url: str, dest: Path, md5: str) -> None:
    if dest.exists() and md5_file(dest) == md5:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(".part")
    subprocess.run(["curl", "-sSfL", "--retry", "5", "-A", upstream.HEADERS["User-Agent"],
                    "-o", str(part), url], check=True)
    got = md5_file(part)
    if got != md5:
        raise SystemExit(f"{url}: MD5 {got}, the download page lists {md5}")
    part.replace(dest)


def member(names: list[str], pattern: str) -> str:
    hits = [n for n in names if re.search(pattern, n, re.I)]
    if len(hits) != 1:
        raise SystemExit(f"expected one zip member matching {pattern}, found {hits}")
    return hits[0]


def read_vat(path: Path) -> list[dict]:
    """Rows of a dBase III table (the ``.tif.vat.dbf`` value attribute table)."""
    import struct
    data = path.read_bytes()
    count, header_len, record_len = struct.unpack("<IHH", data[4:12])
    fields = []
    pos = 32
    while data[pos] != 0x0D:
        name = data[pos:pos + 11].split(b"\0")[0].decode("ascii")
        ftype = chr(data[pos + 11])
        flen = data[pos + 16]
        fields.append((name, ftype, flen))
        pos += 32
    rows = []
    for i in range(count):
        rec = data[header_len + i * record_len: header_len + (i + 1) * record_len]
        if rec[:1] == b"*":
            continue
        off = 1
        row = {}
        for name, ftype, flen in fields:
            raw = rec[off:off + flen].decode("latin-1").strip()
            off += flen
            if ftype in "NF":
                row[name] = float(raw) if raw else None
            else:
                row[name] = raw
        rows.append(row)
    return rows


def read_csv(data: bytes) -> tuple[list[str], list[dict]]:
    text = data.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    return list(reader.fieldnames or []), list(reader)


def fgdc_facts(xml: str, label_field: str) -> dict:
    def tags(tag: str, text: str = xml) -> list[str]:
        return [re.sub(r"\s+", " ", html_unescape(x)).strip()
                for x in re.findall(rf"<{tag}>(.*?)</{tag}>", text, re.S)]
    facts = {"title": tags("title")[0], "pubdate": tags("pubdate")[0],
             "edition": tags("edition")[0], "useconst": tags("useconst")[0],
             "doi": next((u for u in tags("onlink") if "doi.org" in u), None),
             "abstract": tags("abstract")[0], "purpose": tags("purpose")[0],
             "caldate": tags("caldate")[0], "update": tags("update")[0],
             "bounding": {k: float(tags(k)[0]) for k in
                          ("westbc", "eastbc", "northbc", "southbc")}}
    # The display field's coded values and their definitions (attr/edom).
    defs = {}
    for attr in re.findall(r"<attr>(.*?)</attr>", xml, re.S):
        label = tags("attrlabl", attr)
        if label and label[0] == label_field:
            for edom in re.findall(r"<edom>(.*?)</edom>", attr, re.S):
                v, d = tags("edomv", edom), tags("edomvd", edom)
                if v and d:
                    defs[v[0]] = d[0]
            facts["label_definition"] = (tags("attrdef", attr) or [None])[0]
    facts["value_definitions"] = defs
    return facts


def html_unescape(s: str) -> str:
    import html
    return html.unescape(s)


def nodata_for(rows: list[dict], declared: float | None,
               pixels: int) -> tuple[int, int, int]:
    """The nodata value the COG declares, the number of cells holding it, and
    how many of those cells hold the declared nodata in the source.

    LANDFIRE uses two conventions. CONUS and Hawaii: the attribute table
    lists the fill, -9999, with its count, and the GeoTIFF declares 32767.
    Cells the table leaves out read as 32767: GDAL fills tiles missing from
    the file with the declared nodata (LF2025_CC_CONUS lacks 1,048,576 cells
    of ocean). The COG writes them as -9999 too. Alaska: the GeoTIFF
    declares -32768 and the table leaves those cells out, so their count is
    the raster's cells less the table's; the COG keeps -32768. Anything else
    stops the conversion."""
    values = {int(r["Value"]): int(r["Count"]) for r in rows}
    listed = sum(values.values())
    if UPSTREAM_NODATA in values or ALASKA_NODATA in values:
        raise SystemExit(f"cells hold {UPSTREAM_NODATA} or {ALASKA_NODATA}: unknown convention")
    if listed > pixels:
        raise SystemExit(f"the attribute table counts {listed} cells of {pixels}")
    if FILL in values and declared == UPSTREAM_NODATA:
        return FILL, values[FILL] + pixels - listed, pixels - listed
    if FILL not in values and declared == ALASKA_NODATA:
        return ALASKA_NODATA, pixels - listed, pixels - listed
    raise SystemExit(f"nodata {declared} with fill {FILL} "
                     f"{'listed' if FILL in values else 'not listed'}: unknown convention")


def vat_statistics(rows: list[dict], nodata_pixels: int) -> dict[str, str]:
    """Band statistics over the mapped cells: every value but the fill, with
    ``nodata_pixels`` cells outside the mapped area."""
    pairs = [(int(r["Value"]), int(r["Count"])) for r in rows if int(r["Value"]) != FILL]
    n = sum(c for _, c in pairs)
    total = n + nodata_pixels
    mean = sum(v * c for v, c in pairs) / n
    var = sum(c * (v - mean) ** 2 for v, c in pairs) / n
    return {"STATISTICS_MINIMUM": str(min(v for v, _ in pairs)),
            "STATISTICS_MAXIMUM": str(max(v for v, _ in pairs)),
            "STATISTICS_MEAN": repr(mean), "STATISTICS_STDDEV": repr(var ** 0.5),
            "STATISTICS_VALID_PERCENT": f"{100 * n / total:.4f}"}


def value_counts(path: Path) -> dict[int, int]:
    """How many cells hold each value, read block by block."""
    import numpy as np
    import rasterio
    counts = np.zeros(65536, np.int64)
    with rasterio.open(path) as ds:
        for _, window in ds.block_windows(1):
            counts += np.bincount(ds.read(1, window=window).view(np.uint16).ravel(),
                                  minlength=65536)
    return {int(np.int16(np.uint16(v))): int(c) for v in np.nonzero(counts)[0]
            for c in [counts[v]]}


def band_checksum(path: Path) -> int:
    out = subprocess.run(["gdalinfo", "-checksum", str(path)], check=True,
                         capture_output=True, text=True).stdout
    sums = re.findall(r"Checksum=(\d+)", out)
    # The first checksum is band 1 at full resolution; overviews follow.
    return int(sums[0])


def footprint_bbox(geom: dict) -> list[float]:
    """The STAC bbox of a footprint. A footprint cut at the antimeridian (a
    MultiPolygon with parts on both sides of 180 degrees) gets a bbox whose
    west edge is east of its east edge, as the STAC spec asks."""
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    parts = [[pt for ring in poly for pt in ring] for poly in polys]
    lats = [y for pts in parts for _, y in pts]
    east_side = [pts for pts in parts if min(x for x, _ in pts) >= 0]
    west_side = [pts for pts in parts if max(x for x, _ in pts) <= 0]
    if geom["type"] == "MultiPolygon" and east_side and west_side:
        west = min(x for pts in east_side for x, _ in pts)
        east = max(x for pts in west_side for x, _ in pts)
    else:
        lons = [x for pts in parts for x, _ in pts]
        west, east = min(lons), max(lons)
    return [round(west, 6), round(min(lats), 6), round(east, 6), round(max(lats), 6)]


def header(path: Path) -> dict:
    """The raster facts the catalog publishes, read from the COG.

    The footprint is the raster's rectangle in its own CRS, densified and
    transformed to WGS 84; GDAL cuts it at the antimeridian (Alaska's
    Aleutians), giving a MultiPolygon."""
    import rasterio
    from rasterio.warp import transform_geom
    with rasterio.open(path) as ds:
        b = ds.bounds
        ring = []
        n = 32
        for i in range(n):
            ring.append((b.left + (b.right - b.left) * i / n, b.top))
        for i in range(n):
            ring.append((b.right, b.top - (b.top - b.bottom) * i / n))
        for i in range(n):
            ring.append((b.right - (b.right - b.left) * i / n, b.bottom))
        for i in range(n):
            ring.append((b.left, b.bottom + (b.top - b.bottom) * i / n))
        ring.append(ring[0])
        geom = transform_geom(ds.crs, "EPSG:4326", {"type": "Polygon", "coordinates": [ring]},
                              precision=6)
        geom = json.loads(json.dumps(geom))  # plain lists, not tuples
        projjson = ds.crs.to_dict(projjson=True)
        if not projjson:
            raise SystemExit(f"{path}: the CRS has no PROJJSON")
        tags = ds.tags(1)
        return {
            "shape": [ds.height, ds.width],
            "transform": list(ds.transform)[:6],
            "crs_wkt": ds.crs.to_wkt(),
            "projjson": projjson,
            "epsg": ds.crs.to_epsg(),
            "bounds": [b.left, b.bottom, b.right, b.top],
            "bbox": footprint_bbox(geom),
            "geometry": geom,
            "dtype": ds.dtypes[0],
            "nodata": ds.nodata,
            "blocksize": list(ds.block_shapes[0]),
            "overviews": ds.overviews(1),
            "compression": ds.compression.value if ds.compression else None,
            "statistics": {k: float(v) for k, v in tags.items()
                           if k in ("STATISTICS_MINIMUM", "STATISTICS_MAXIMUM",
                                    "STATISTICS_MEAN", "STATISTICS_STDDEV",
                                    "STATISTICS_VALID_PERCENT")},
        }


def refresh_headers(keys: list[str]) -> None:
    """Re-read the header of COGs already converted, without converting again."""
    base = data_dir()
    with state_lock():
        state = load_state()
        for key, rec in state["items"].items():
            if keys and key not in keys:
                continue
            cog = base / rec["cog"]["path"]
            if cog.stat().st_size != rec["cog"]["size"]:
                raise SystemExit(f"{key}: {cog} is not the recorded COG")
            rec["cog"]["header"] = header(cog)
            rec["nodata"] = int(rec["cog"]["header"]["nodata"])
            print(f"{key}: header refreshed")
        save_state(state)


def write_vat_parquet(rows: list[dict], fields: list[str], csv_rows: list[dict],
                      code: str, out: Path) -> list[dict]:
    """The classes present in the region: the VAT's value and pixel count,
    joined to every column of the CSV (by VALUE). Returns the joined rows."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    by_value = {int(r["VALUE"]): r for r in csv_rows}
    vat = sorted(rows, key=lambda r: int(r["Value"]))
    joined = []
    for r in vat:
        value = int(r["Value"])
        if value == FILL:
            continue
        c = by_value.get(value)
        if c is None:
            raise SystemExit(f"{code}: value {value} is in the raster but not in the CSV")
        rec = {"VALUE": value, "PIXELS": int(r["Count"])}
        for f in fields:
            if f != "VALUE":
                rec[f] = c[f]
        joined.append(rec)
    cols = {"VALUE": pa.array([r["VALUE"] for r in joined], pa.int16()),
            "PIXELS": pa.array([r["PIXELS"] for r in joined], pa.int64())}
    for f in fields:
        if f == "VALUE":
            continue
        vals = [r[f] for r in joined]
        if f in ("R", "G", "B"):
            cols[f] = pa.array([int(v) for v in vals], pa.uint8())
        elif f in ("RED", "GREEN", "BLUE"):
            cols[f] = pa.array([float(v) for v in vals], pa.float64())
        else:
            ints = all(re.fullmatch(r"-?\d+", v or "") for v in vals)
            cols[f] = pa.array([int(v) for v in vals], pa.int32()) if ints and vals \
                else pa.array(vals, pa.string())
    table = pa.table(cols)
    pq.write_table(table, out, compression="zstd", row_group_size=4096)
    return joined


def convert_one(layer: dict, region: str, version: str, listed: dict, zips: Path,
                out_root: Path, scratch: Path) -> tuple[str, dict]:
    code = layer["code"]
    key = f"{layer['id']}/{region.lower()}"
    url = listed["url"]
    name = f"{version}_{code}_{region}"
    zpath = zips / f"{name}.zip"
    download(url, zpath, listed["md5"])
    head = upstream.head(url)
    if head["size"] != zpath.stat().st_size:
        raise SystemExit(f"{url}: HEAD says {head['size']} bytes, the local zip has "
                         f"{zpath.stat().st_size}")
    rel_dir = f"{layer['id']}/{layer['id']}-{region.lower()}"
    out_dir = out_root / rel_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=f"{name}-", dir=scratch))
    try:
        with zipfile.ZipFile(zpath) as zf:
            names = zf.namelist()
            tif_m = member(names, rf"/Tif/{name}\.tif$")
            vat_m = member(names, rf"/Tif/{name}\.tif\.vat\.dbf$")
            csv_m = member(names, r"/CSV_Data/[^/]+\.csv$")
            xml_m = member(names, rf"/General_Metadata/{name}\.xml$")
            for m in (tif_m, vat_m, csv_m, xml_m):
                zf.extract(m, work)
            csv_bytes = zf.read(csv_m)
            xml_bytes = zf.read(xml_m)
        src = work / tif_m
        vat_rows = read_vat(work / vat_m)
        import rasterio
        with rasterio.open(src) as ds:
            declared, pixels = ds.nodata, ds.width * ds.height
        try:
            nodata, fill_pixels, unlisted = nodata_for(vat_rows, declared, pixels)
        except SystemExit as exc:
            raise SystemExit(f"{key}: {exc}") from None
        fields, csv_rows = read_csv(csv_bytes)
        if layer["label_field"] not in fields:
            raise SystemExit(f"{key}: the CSV has no {layer['label_field']} column: {fields}")
        cog = out_dir / f"{name}.tif"
        tmp_cog = out_dir / f"{name}.tif.tmp"
        # The nodata tag goes on a VRT first. When the COG's nodata differs
        # from the source's, the source's nodata cells (missing tiles) are
        # left transparent, so they read as the COG's nodata.
        vrt = work / f"{name}.vrt"
        subprocess.run(["gdal_translate", "-q", "-of", "VRT", "-a_nodata", str(nodata),
                        str(src), str(vrt)], check=True)
        remap = unlisted and nodata != declared
        # The source's statistics count the fill cells as data, and GDAL's
        # -stats on a one-source VRT reads the source with its own nodata
        # (32767), so it would count them too. Replace them with exact
        # statistics from the value attribute table's pixel counts.
        text = re.sub(r"<Metadata>.*?</Metadata>", "", vrt.read_text(), flags=re.S)
        stats = vat_statistics(vat_rows, fill_pixels)
        mdi = "".join(f'<MDI key="{k}">{v}</MDI>' for k, v in stats.items())
        text, n = re.subn(r'(<VRTRasterBand dataType="Int16" band="1"[^>]*>)',
                          lambda m: f"{m.group(1)}<Metadata>{mdi}</Metadata>", text, count=1)
        if n != 1:
            raise SystemExit(f"{key}: the VRT has no Int16 band 1")
        if remap:
            text, n = re.subn(r"<SimpleSource>(.*?)</SimpleSource>",
                              lambda m: f"<ComplexSource>{m.group(1)}"
                                        f"<NODATA>{int(declared)}</NODATA></ComplexSource>",
                              text, count=1, flags=re.S)
            if n != 1:
                raise SystemExit(f"{key}: the VRT has no simple source")
        vrt.write_text(text)
        subprocess.run([
            "gdal_translate", "-q", "-of", "COG",
            "-co", "COMPRESS=DEFLATE", "-co", "PREDICTOR=2", "-co", "LEVEL=9",
            "-co", "BLOCKSIZE=512", "-co", "RESAMPLING=NEAREST",
            "-co", "OVERVIEWS=IGNORE_EXISTING",
            "-co", "NUM_THREADS=8", "-co", "BIGTIFF=IF_SAFER",
            "--config", "GDAL_CACHEMAX", "2048",
            str(vrt), str(tmp_cog)], check=True)
        b = band_checksum(tmp_cog)
        if remap:
            # The source's missing tiles became nodata, so its checksum
            # differs; prove instead that every value's count in the COG is
            # the attribute table's, and nodata the rest.
            expected = {int(r["Value"]): int(r["Count"]) for r in vat_rows}
            expected[nodata] = fill_pixels
            found = value_counts(tmp_cog)
            if found != expected:
                diff = {v: (found.get(v), expected.get(v)) for v in set(found) | set(expected)
                        if found.get(v) != expected.get(v)}
                raise SystemExit(f"{key}: COG value counts differ (COG, table): {diff}")
        else:
            a = band_checksum(src)
            if a != b:
                raise SystemExit(f"{key}: band checksum {b} differs from the source's {a}")
        tmp_cog.replace(cog)
        aux = out_dir / f"{name}.tif.aux.xml"
        if aux.exists():
            aux.unlink()
        csv_out = out_dir / f"{name}.csv"
        csv_out.write_bytes(csv_bytes)
        xml_out = out_dir / f"{name}.xml"
        xml_out.write_bytes(xml_bytes)
        pq_out = out_dir / f"{name}_classes.parquet"
        joined = write_vat_parquet(vat_rows, fields, csv_rows, key, pq_out)
        rec = {
            "layer": layer["id"], "code": code, "region": region, "version": version,
            "zip": {"url": url, "md5": listed["md5"], "size": zpath.stat().st_size,
                    "etag": head["etag"], "last_modified": head["last_modified"],
                    "size_label": listed["size_label"]},
            "cog": {"path": f"{rel_dir}/{cog.name}",
                    "size": cog.stat().st_size, "md5": md5_file(cog),
                    "band_checksum": b, "header": header(cog)},
            "csv": {"path": f"{rel_dir}/{csv_out.name}",
                    "size": csv_out.stat().st_size, "md5": md5_file(csv_out),
                    "member": csv_m, "fields": fields},
            "xml": {"path": f"{rel_dir}/{xml_out.name}",
                    "size": xml_out.stat().st_size, "md5": md5_file(xml_out),
                    "fgdc": fgdc_facts(xml_bytes.decode("utf-8", "replace"),
                                       layer["label_field"])},
            "classes_parquet": {"path": f"{rel_dir}/{pq_out.name}",
                                "size": pq_out.stat().st_size, "md5": md5_file(pq_out),
                                "rows": len(joined)},
            "classes": joined,
            "nodata": nodata,
            "fill_pixels": fill_pixels,
            "source_nodata_pixels": unlisted,
            "converted": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        return key, rec
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--only", action="append", default=[],
                    help="<layer>/<region>, e.g. fbfm40/hi (repeatable)")
    ap.add_argument("--zips", type=Path,
                    default=Path(os.environ.get("LANDFIRE_ZIPS", "/scratch/landfire-dl/zips")))
    ap.add_argument("--scratch", type=Path,
                    default=Path(os.environ.get("LANDFIRE_SCRATCH", "/scratch/landfire-dl/x")))
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--refresh-headers", action="store_true",
                    help="re-read the headers of converted COGs, convert nothing")
    args = ap.parse_args()
    if args.refresh_headers:
        refresh_headers(args.only)
        return 0
    layers = upstream.load_layers()
    version = layers["version"]
    found = upstream.layer_zips(upstream.listing(), layers)
    todo = []
    for layer in layers["layers"]:
        for region in layers["regions"]:
            key = f"{layer['id']}/{region.lower()}"
            if args.only and key not in args.only:
                continue
            listed = found.get((layer["code"], region), {}).get(version)
            if not listed or not listed.get("md5"):
                raise SystemExit(f"{key}: {version} is not on the download page with a checksum")
            todo.append((layer, region, listed))
    # CONUS first: the longest jobs start earliest.
    todo.sort(key=lambda t: t[1] != "CONUS")
    out_root = data_dir()
    args.scratch.mkdir(parents=True, exist_ok=True)
    state = load_state()
    failed = []
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        futs = {pool.submit(convert_one, lay, reg, version, lst, args.zips, out_root,
                            args.scratch): f"{lay['id']}/{reg.lower()}"
                for lay, reg, lst in todo}
        for fut in as_completed(futs):
            try:
                key, rec = fut.result()
            except BaseException as exc:  # noqa: BLE001 - report every failure
                failed.append(futs[fut])
                print(f"FAILED {futs[fut]}: {exc}", flush=True)
                continue
            with state_lock():
                state = load_state()
                state["items"][key] = rec
                save_state(state)
            print(f"{key}: {rec['cog']['size'] / 1e9:.2f} GB COG, "
                  f"{len(rec['classes'])} classes", flush=True)
    if failed:
        print(f"{len(failed)} failed: {failed}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
