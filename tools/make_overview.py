"""Build each collection's overview COGs and its thumbnail.

One grid serves every collection: Web Mercator at zoom 8 (611.5 m pixels),
from 180 W to 64 W and from 18 N to 72 N, so CONUS, Alaska and Hawaii sit in
one picture. Each region's COG is warped onto it with nearest-neighbour
resampling (GDAL reads the COG's internal overview nearest the target
resolution), and the class codes are painted with the colours of each
rendering in ``tools/styles.py``: an 8-bit RGBA COG, transparent where there
is no data, with each band's statistics embedded. Alaska's westernmost
Aleutians, west of the 180th meridian (about 172 E to 180), fall outside the
grid; the data keeps them.

The thumbnail frames the region ``styles.FRAMES`` names, at 1024 x 683 px,
over the Esri World Light Gray canvas, from the default overview. The render
fails when less than a fifth of the frame is coloured.

It also samples each collection's CONUS COG at ``build_catalog.POINT`` for the
documented point recipe.

Records go to ``work/state/state.json`` under ``overviews["<layer>/<name>"]``,
``thumbnails["<layer>"]`` and ``points["<layer>"]``.

    python tools/make_overview.py                 # every collection
    python tools/make_overview.py fbfm40 evt      # some
    python tools/make_overview.py --points-only   # the point samples alone
"""
from __future__ import annotations

import hashlib
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import rasterio
import rasterio.shutil
from PIL import Image
from rasterio.enums import ColorInterp
from rasterio.transform import Affine

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import styles  # noqa: E402
import upstream  # noqa: E402
from convert import data_dir, load_state, update_state  # noqa: E402

R = 6378137.0
ZOOM = 8
RES = 2 * math.pi * R / 256 / 2 ** ZOOM
FILL = -9999
CATALOG = ROOT / "catalog"
W, H = 1024, 683
MIN_COVER = 0.2
BASEMAP = """<GDAL_WMS><Service name="TMS"><ServerUrl>https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/${z}/${y}/${x}</ServerUrl></Service>
<DataWindow><UpperLeftX>-20037508.34</UpperLeftX><UpperLeftY>20037508.34</UpperLeftY><LowerRightX>20037508.34</LowerRightX><LowerRightY>-20037508.34</LowerRightY><TileLevel>15</TileLevel><TileCountX>1</TileCountX><TileCountY>1</TileCountY><YOrigin>top</YOrigin></DataWindow>
<Projection>EPSG:3857</Projection><BlockSizeX>256</BlockSizeX><BlockSizeY>256</BlockSizeY><BandsCount>3</BandsCount></GDAL_WMS>"""


def merc(lon: float, lat: float) -> tuple[float, float]:
    return R * math.radians(lon), R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def grid() -> tuple[Affine, int, int]:
    west, north = merc(-180, 72)
    east, south = merc(-64, 18)
    w = math.ceil((east - west) / RES)
    h = math.ceil((north - south) / RES)
    return Affine(RES, 0, west, 0, -RES, north), w, h


def md5_file(path: Path) -> str:
    digest = hashlib.md5()  # noqa: S324 - a checksum
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 22), b""):
            digest.update(chunk)
    return digest.hexdigest()


def warp_region(cog: Path, transform: Affine, w: int, h: int, tmp: Path) -> np.ndarray:
    """The region's codes on the overview grid (FILL elsewhere)."""
    west, north = transform.c, transform.f
    east, south = west + RES * w, north - RES * h
    out = tmp / f"{cog.stem}-3857.tif"
    subprocess.run(["gdalwarp", "-q", "-overwrite", "-t_srs", "EPSG:3857",
                    "-te", str(west), str(south), str(east), str(north), "-ts", str(w), str(h),
                    "-r", "near", "-dstnodata", str(FILL), "-wo", "NUM_THREADS=8",
                    "-co", "TILED=YES", "-co", "COMPRESS=DEFLATE", str(cog), str(out)],
                   check=True)
    with rasterio.open(out) as ds:
        return ds.read(1)


def mosaic(layer_id: str, items: list[dict], base: Path) -> tuple[np.ndarray, Affine]:
    transform, w, h = grid()
    codes = np.full((h, w), FILL, np.int16)
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmpdir:
        for rec in items:
            arr = warp_region(base / rec["cog"]["path"], transform, w, h, Path(tmpdir))
            hit = arr != FILL
            if (codes[hit] != FILL).any():
                raise SystemExit(f"{layer_id}: regions overlap on the overview grid")
            codes[hit] = arr[hit]
    return codes, transform


def lut_for(layer_id: str, rendering: str, items: list[dict]) -> dict[int, tuple]:
    lut = {}
    for rec in items:
        for row in rec["classes"]:
            hexc = styles.colour_of(layer_id, rendering, row["VALUE"], row)
            if hexc is None:
                raise SystemExit(f"{layer_id}: value {row['VALUE']} ({rec['region']}) has no "
                                 f"colour in the {rendering} rendering; extend tools/styles.py")
            rgb = (int(hexc[1:3], 16), int(hexc[3:5], 16), int(hexc[5:7], 16))
            if lut.setdefault(row["VALUE"], rgb) != rgb:
                raise SystemExit(f"{layer_id}: value {row['VALUE']} has two colours")
    return lut


def write_rgba(codes: np.ndarray, transform: Affine, lut: dict[int, tuple], out: Path) -> dict:
    table = np.zeros((65536, 4), np.uint8)
    for v, (r, g, b) in lut.items():
        table[v & 0xFFFF] = (r, g, b, 255)
    rgba = table[codes.view(np.uint16)].transpose(2, 0, 1)
    if (codes != FILL).any() and not rgba[3][codes != FILL].all():
        raise SystemExit(f"{out.name}: a code on the map has no colour")
    h, w = codes.shape
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
        plain = Path(tmp) / "plain.tif"
        with rasterio.open(plain, "w", driver="GTiff", height=h, width=w, count=4,
                           dtype="uint8", crs="EPSG:3857", transform=transform,
                           photometric="RGB", alpha="YES", tiled=True, blockxsize=512,
                           blockysize=512, compress="DEFLATE") as dst:
            dst.write(rgba)
            dst.colorinterp = [ColorInterp.red, ColorInterp.green, ColorInterp.blue,
                               ColorInterp.alpha]
            for i, band in enumerate(rgba, 1):
                dst.update_tags(i, STATISTICS_MINIMUM=int(band.min()),
                                STATISTICS_MAXIMUM=int(band.max()),
                                STATISTICS_MEAN=float(band.mean()),
                                STATISTICS_STDDEV=float(band.std()),
                                STATISTICS_VALID_PERCENT=100)
        out.parent.mkdir(parents=True, exist_ok=True)
        rasterio.shutil.copy(str(plain), str(out), driver="COG", compress="DEFLATE",
                             overview_resampling="nearest", blocksize=512)
    with rasterio.open(out) as ds:
        if ds.count != 4 or ds.colorinterp[3] != ColorInterp.alpha \
                or "STATISTICS_MEAN" not in ds.tags(1):
            raise SystemExit(f"{out.name}: the bands or statistics did not survive the copy")
        b = ds.bounds
    values, counts = np.unique(codes[codes != FILL], return_counts=True)
    return {"size": out.stat().st_size, "md5": md5_file(out), "shape": [h, w],
            "proj_bbox": [b.left, b.bottom, b.right, b.top], "transform": list(transform)[:6],
            "values": [int(v) for v in values], "pixels": [int(c) for c in counts]}


def frame(layer_id: str) -> list[float]:
    lon, lat, width, _ = styles.FRAMES[layer_id]
    cx, cy = merc(lon, lat)
    half_w = R * math.radians(width) / 2
    half_h = half_w * H / W
    return [cx - half_w, cy - half_h, cx + half_w, cy + half_h]


def thumbnail(layer_id: str, overview: Path, out: Path) -> dict:
    b = frame(layer_id)
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmpdir:
        tmp = Path(tmpdir)
        wms = tmp / "basemap.xml"
        wms.write_text(BASEMAP)
        layers = []
        for src, alg in ((wms, "bilinear"), (overview, "near")):
            dst = tmp / f"{src.stem}-frame.tif"
            subprocess.run(["gdalwarp", "-q", "-overwrite", "-t_srs", "EPSG:3857",
                            "-te", *map(str, b), "-ts", str(W), str(H), "-r", alg,
                            str(src), str(dst)], check=True, cwd=tmp,
                           env=dict(os.environ, GDAL_DEFAULT_WMS_CACHE_PATH=str(tmp / "c")))
            with rasterio.open(dst) as ds:
                layers.append(ds.read().transpose(1, 2, 0).astype(np.float32))
    base, rgba = layers
    alpha = rgba[..., 3:4] / 255
    img = base[..., :3] * (1 - alpha) + rgba[..., :3] * alpha
    cover = float((alpha[..., 0] > 0).mean())
    if cover < MIN_COVER:
        raise SystemExit(f"{layer_id}: only {cover:.0%} of the frame is coloured")
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(img.astype(np.uint8)).save(out, optimize=True)
    return {"md5": md5_file(out), "size": out.stat().st_size, "cover": round(cover, 3),
            "frame": list(styles.FRAMES[layer_id])}


def sample_point(layer_id: str, items: list[dict], base: Path) -> dict:
    """What the documented point recipe prints, read from the local files.

    tests/test_doc_queries.py runs the recipe against the published files and
    compares its output with this."""
    import duckdb
    from rasterio.warp import transform
    from build_catalog import POINT
    lon, lat, _ = POINT
    rec = next(r for r in items if r["region"] == "CONUS")
    with rasterio.open(base / rec["cog"]["path"]) as ds:
        (x,), (y,) = transform("EPSG:4326", ds.crs, [lon], [lat])
        code = int(next(ds.sample([(x, y)]))[0])
    cur = duckdb.connect().execute(
        "SELECT * EXCLUDE (R, G, B, RED, GREEN, BLUE) FROM read_parquet(?) WHERE VALUE = ?",
        [str(base / rec["classes_parquet"]["path"]), code])
    row = dict(zip([d[0] for d in cur.description], cur.fetchone()))
    return {"code": code, "output": repr(row), "cog_md5": rec["cog"]["md5"]}


def main() -> int:
    layers = upstream.load_layers()
    args = sys.argv[1:]
    points_only = "--points-only" in args
    wanted = [a for a in args if a != "--points-only"] or [lay["id"] for lay in layers["layers"]]
    base = data_dir()
    state = load_state()
    for layer_id in wanted:
        items = [rec for rec in state["items"].values() if rec["layer"] == layer_id]
        if len(items) != len(layers["regions"]):
            raise SystemExit(f"{layer_id}: {len(items)} regions converted, "
                             f"{len(layers['regions'])} expected; run tools/convert.py")
        update_state("points", layer_id, sample_point(layer_id, items, base))
        if points_only:
            print(f"{layer_id}: point sampled", flush=True)
            continue
        codes, transform = mosaic(layer_id, items, base)
        sources = {rec["region"]: rec["cog"]["md5"] for rec in items}
        for r in styles.renderings(layer_id):
            out = base / layer_id / f"overview-{r['name']}.tif"
            rec = write_rgba(codes, transform, lut_for(layer_id, r["name"], items), out)
            rec.update({"path": f"{layer_id}/{out.name}", "sources": sources,
                        "definition": styles.definition_digest(layer_id)})
            update_state("overviews", f"{layer_id}/{r['name']}", rec)
            print(f"{layer_id}/{r['name']}: {rec['size'] / 1e6:.1f} MB", flush=True)
            if r["default"]:
                thumb = thumbnail(layer_id, out, CATALOG / layer_id / "thumbnail.png")
                thumb.update({"overview_md5": rec["md5"]})
                update_state("thumbnails", layer_id, thumb)
                print(f"{layer_id}: thumbnail, {thumb['cover']:.0%} coloured", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
