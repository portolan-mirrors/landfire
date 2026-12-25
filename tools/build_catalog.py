"""Write the whole catalog tree from the build state.

Reads ``work/state/state.json`` (written by tools/convert.py and
tools/make_overview.py) and ``tools/layers.json``, and writes, under
``catalog/``:

* the root ``catalog.json``, ``README.md`` and ``AGENTS.md``;
* per layer, ``collection.json``, ``README.md``, ``AGENTS.md`` and
  ``styles/*.json`` (tracked in git);
* per layer, the items ``<layer>-<region>/<layer>-<region>.json`` and
  ``items.parquet`` (stac-geoparquet), git-ignored: generated and published.

Nothing under ``catalog/`` is hand-written: edit this generator, the layer
definitions in ``tools/layers.json`` or the renderings in ``tools/styles.py``.

    python tools/build_catalog.py                    # from work/state/state.json
    python tools/build_catalog.py --from-published   # fetch sync/state.json first
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import styles  # noqa: E402
import upstream  # noqa: E402

CATALOG = ROOT / "catalog"
STATE_FILE = Path(os.environ.get("LANDFIRE_STATE", ROOT / "work" / "state" / "state.json"))
PUBLIC = "https://data.source.coop/portolan-mirrors/landfire"
REPO = "https://github.com/portolan-mirrors/landfire"
HOSTING = "https://source.coop/portolan-mirrors/landfire"
BROWSER = "https://browser.portolan-sdi.org/#/external/"
DOWNLOADS = "https://landfire.gov/data/FullExtentDownloads"
LANDFIRE = "https://landfire.gov/"
LICENSE_URL = "https://creativecommons.org/publicdomain/zero/1.0/"
CONTACT = "nissim@radiant.earth"
ISSUE = "https://github.com/portolan-sdi/portolan-data/issues/125"
PORTOLAN_SCHEMA = "https://schemas.portolan-sdi.org/portolan/v0.3.0/schema.json"
EXT = {
    "portolan": PORTOLAN_SCHEMA,
    "item_assets": "https://stac-extensions.github.io/item-assets/v1.0.0/schema.json",
    "file": "https://stac-extensions.github.io/file/v2.1.0/schema.json",
    "proj": "https://stac-extensions.github.io/projection/v2.0.0/schema.json",
    "raster": "https://stac-extensions.github.io/raster/v2.0.0/schema.json",
    "classification": "https://stac-extensions.github.io/classification/v2.0.0/schema.json",
    "sci": "https://stac-extensions.github.io/scientific/v1.0.0/schema.json",
    "contacts": "https://stac-extensions.github.io/contacts/v1.0.0/schema.json",
    "table": "https://stac-extensions.github.io/table/v1.2.0/schema.json",
    "render": "https://stac-extensions.github.io/render/v2.0.0/schema.json",
}
# portolan-browser's discrete colormap table holds at most 1,024 entries; an
# item with more classes gets no render rather than a truncated one.
MAX_RENDER_CLASSES = 1024


def class_renders(lay, nodata: int) -> dict:
    """Renders of the data COG, one per rendering in tools/styles.py (the
    default first, as the overviews and styles order them): every code
    present in any region keyed to the colour that rendering gives it, so an
    item page draws the full-resolution COG as the collection's overview
    looks. Codes without a colour draw transparent, like nodata."""
    out = {}
    for r in styles.renderings(lay.id):
        cmap = {}
        for value, row in sorted(lay.all_classes().items()):
            colour = styles.colour_of(lay.id, r["name"], value, row)
            if colour:
                cmap[str(value)] = [int(colour[i:i + 2], 16) for i in (1, 3, 5)] + [255]
        if len(cmap) > MAX_RENDER_CLASSES:
            print(f"notice: {lay.id} {r['name']}: {len(cmap)} classes, over the "
                  f"{MAX_RENDER_CLASSES} a render may hold; the items get no {r['name']} render")
            continue
        if cmap:
            out[r["name"]] = {"title": r["title"], "assets": ["data"], "colormap": cmap,
                              "nodata": nodata}
    return out


COG = "image/tiff; application=geotiff; profile=cloud-optimized"
PARQUET = "application/vnd.apache.parquet"
MULTIHASH = "d50110"
UPSTREAM_NODATA = 32767
POINT = (-118.75, 34.08, "the Santa Monica Mountains, California")
FAQ = "https://landfire.gov/faqs"
# The citation model on LANDFIRE's FAQ page ("LANDFIRE spatial data products"),
# with the last update from the FGDC publication date, and the release DOI.
CITATION = ("LANDFIRE: LANDFIRE {layer} layer. ({month} - last update). U.S. Department of "
            "Interior, Geological Survey, and U.S. Department of Agriculture. [Online]. "
            "Available: https://landfire.gov/data/FullExtentDownloads. "
            "{doi}")


# ----------------------------------------------------------------- helpers

def multihash(md5_hex: str) -> str:
    return MULTIHASH + md5_hex


def md5_file(path: Path) -> str:
    digest = hashlib.md5()  # noqa: S324 - a checksum
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def dump(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.rstrip() + "\n")


def browser(rel_json: str) -> str:
    return BROWSER + f"{PUBLIC}/{rel_json}".removeprefix("https://")


def nav_links(rel_json: str) -> list[dict]:
    return [
        {"rel": "alternate", "href": browser(rel_json), "type": "text/html",
         "title": "Open in the data browser"},
        {"rel": "vcs", "href": REPO, "type": "text/html", "title": "Source repository"},
        {"rel": "issues", "href": f"{REPO}/issues", "type": "text/html",
         "title": "Report a problem"},
        {"rel": "about", "href": HOSTING, "type": "text/html",
         "title": "Hosting repository on Source Cooperative"},
    ]


def nav_line(rel_json: str) -> str:
    return (f"[Open in data browser]({browser(rel_json)}) · [Source repository]({REPO}) · "
            f"[Report a problem]({REPO}/issues) · [Hosting repository]({HOSTING})")


def doc_links() -> list[dict]:
    return [
        {"rel": "describedby", "href": "./README.md", "type": "text/markdown", "title": "README"},
        {"rel": "agents", "href": "./AGENTS.md", "type": "text/markdown", "title": "Agent guide"},
    ]


def fmt_int(n: int) -> str:
    return f"{n:,}"


def gb(n: int) -> str:
    return f"{n / 1e9:.2f} GB" if n >= 1e8 else f"{n / 1e6:.1f} MB"


def slug(text: str) -> str:
    s = re.sub(r"[^0-9A-Za-z]+", "-", text).strip("-")
    return s or "class"


def iso_date(yyyymmdd: str) -> str:
    return f"{yyyymmdd[:4]}-{yyyymmdd[4:6]}-{yyyymmdd[6:8]}T00:00:00Z"


def http_date(value: str) -> str:
    from email.utils import parsedate_to_datetime
    return parsedate_to_datetime(value).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------------- state

def state_problems(state) -> list[str]:
    out = []
    if not isinstance(state, dict) or not isinstance(state.get("items"), dict):
        return ["no items map"]
    layers = upstream.load_layers()
    for lay in layers["layers"]:
        for region in layers["regions"]:
            key = f"{lay['id']}/{region.lower()}"
            rec = state["items"].get(key)
            if not isinstance(rec, dict):
                out.append(f"{key}: not converted")
                continue
            for part in ("cog", "csv", "xml", "classes_parquet"):
                p = rec.get(part) or {}
                if not re.fullmatch(r"[0-9a-f]{32}", str(p.get("md5"))) or \
                        not isinstance(p.get("size"), int) or p["size"] <= 0:
                    out.append(f"{key}: {part} has no size or MD5")
            if not rec.get("classes"):
                out.append(f"{key}: no classes")
            if rec.get("version") != layers["version"]:
                out.append(f"{key}: converted from {rec.get('version')}, tools/layers.json says "
                           f"{layers['version']}; run tools/convert.py")
            if not str((rec.get("xml") or {}).get("fgdc", {}).get("doi", "")).startswith(
                    "https://doi.org/"):
                out.append(f"{key}: the FGDC metadata gives no DOI")
        for r in styles.renderings(lay["id"]):
            ov = (state.get("overviews") or {}).get(f"{lay['id']}/{r['name']}")
            if not ov:
                out.append(f"{lay['id']}/{r['name']}: no overview")
                continue
            if ov.get("definition") != styles.definition_digest(lay["id"]):
                out.append(f"{lay['id']}/{r['name']}: built from another definition; "
                           "run tools/make_overview.py")
            srcs = {rec["region"]: rec["cog"]["md5"] for rec in state["items"].values()
                    if isinstance(rec, dict) and rec.get("layer") == lay["id"]}
            if ov.get("sources") != srcs:
                out.append(f"{lay['id']}/{r['name']}: built from other COGs; "
                           "run tools/make_overview.py")
        point = (state.get("points") or {}).get(lay["id"])
        conus = state["items"].get(f"{lay['id']}/conus") or {}
        if not point or point.get("cog_md5") != (conus.get("cog") or {}).get("md5"):
            out.append(f"{lay['id']}: the point sample is not from the current COG; "
                       "run tools/make_overview.py")
        thumb = (state.get("thumbnails") or {}).get(lay["id"])
        default = (state.get("overviews") or {}).get(
            f"{lay['id']}/{styles.default_rendering(lay['id'])}") or {}
        if not thumb or thumb.get("overview_md5") != default.get("md5"):
            out.append(f"{lay['id']}: the thumbnail is not from the current overview")
    return out


def download_published() -> None:
    url = f"{PUBLIC}/sync/state.json"
    try:
        data = urllib.request.urlopen(url, timeout=120).read()
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"{url}: HTTP {exc.code}") from exc
    problems = state_problems(json.loads(data))
    if problems:
        raise SystemExit(f"{url} is not a usable state: {problems[:5]}")
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_bytes(data)


# ------------------------------------------------------------------ layers

class Layer:
    def __init__(self, lay: dict, layers: dict, state: dict):
        self.d = lay
        self.id = lay["id"]
        self.code = lay["code"]
        self.title_short = lay["title"]
        self.version = layers["version"]
        self.version_label = layers["version_label"]
        self.version_number = layers["version_number"]
        self.region_meta = layers["regions"]
        self.items = [state["items"][f"{self.id}/{r.lower()}"] for r in layers["regions"]]
        self.overviews = {r["name"]: state["overviews"][f"{self.id}/{r['name']}"]
                          for r in styles.renderings(self.id)}
        self.thumb = state["thumbnails"][self.id]
        self.fgdc = self.items[0]["xml"]["fgdc"]
        self.title = f"LANDFIRE {self.version_label} {self.title_short}"
        self.kind = lay["kind"]
        self.point_output = state["points"][self.id]["output"]
        self.point_code = state["points"][self.id]["code"]
        pub = self.fgdc["pubdate"]
        month = ["January", "February", "March", "April", "May", "June", "July", "August",
                 "September", "October", "November", "December"][int(pub[4:6]) - 1]
        # The FGDC calendar date (caldate) is the year the data represent.
        self.year = self.fgdc["caldate"]
        if not re.fullmatch(r"\d{4}", self.year):
            raise SystemExit(f"{self.id}: the FGDC calendar date {self.year!r} is not a year")
        self.start = f"{self.year}-01-01T00:00:00Z"
        self.end = f"{self.year}-12-31T23:59:59Z"
        self.doi_url = self.fgdc["doi"]
        self.doi = self.doi_url.removeprefix("https://doi.org/")
        self.doi_title = f"LANDFIRE {self.version_number} ({self.version_label}) data release DOI"
        self.citation = CITATION.format(layer=f"{self.version_label} {self.title_short}",
                                        month=f"{pub[:4]}, {month}", doi=self.doi_url)

    @property
    def items_url(self) -> str:
        return f"{PUBLIC}/{self.id}/items.parquet"

    def item_id(self, rec: dict) -> str:
        return f"{self.id}-{rec['region'].lower()}"

    def region_title(self, rec: dict) -> str:
        return self.region_meta[rec["region"]]["title"]

    def url(self, rel: str) -> str:
        return f"{PUBLIC}/{rel}"

    def all_classes(self) -> dict[int, dict]:
        """Every class present in any region: {value: row} (rows agree)."""
        out = {}
        for rec in self.items:
            for row in rec["classes"]:
                out.setdefault(row["VALUE"], row)
        return dict(sorted(out.items()))

    def pixels(self) -> dict[int, int]:
        out: dict[int, int] = {}
        for rec in self.items:
            for row in rec["classes"]:
                out[row["VALUE"]] = out.get(row["VALUE"], 0) + row["PIXELS"]
        return out

    def label(self, row: dict) -> str:
        return str(row[self.d["label_field"]])

    def definition(self, row: dict) -> str | None:
        """LANDFIRE's FGDC definition of a class, for the layers whose FGDC
        metadata defines their classes (``fgdc_definitions`` in layers.json)."""
        if not self.d.get("fgdc_definitions"):
            return None
        return self.fgdc["value_definitions"].get(self.label(row))

    @property
    def source_updated(self) -> str:
        return max(http_date(rec["zip"]["last_modified"]) for rec in self.items)

    @property
    def updated(self) -> str:
        return max(rec["converted"] for rec in self.items)


# ------------------------------------------------------------------- items

def class_entries(lay: Layer) -> dict[int, dict]:
    """classification:classes entries for every code present in any region, named
    once per layer so a code has the same name in every item."""
    names: set[str] = set()
    out = {}
    for value, row in lay.all_classes().items():
        name = slug(lay.label(row))
        if name in names:
            name = f"{name}-{value}"
        names.add(name)
        c = {"value": value, "name": name, "title": lay.label(row),
             "color_hint": styles.hex_colour(row["R"], row["G"], row["B"])}
        definition = lay.definition(row)
        if definition and definition != lay.label(row):
            c["description"] = definition
        out[value] = c
    return out


def classes_for(lay: Layer, rec: dict) -> list[dict]:
    entries = class_entries(lay)
    return [entries[row["VALUE"]] for row in sorted(rec["classes"], key=lambda r: r["VALUE"])]


def band_for(lay: Layer, rec: dict) -> dict:
    h = rec["cog"]["header"]
    st = h["statistics"]
    nodata = int(h["nodata"])
    band = {"name": lay.code.lower(), "data_type": "int16", "nodata": nodata,
            "description": f"{lay.title_short} code; {nodata} is outside the mapped area.",
            "statistics": {"minimum": st["STATISTICS_MINIMUM"],
                           "maximum": st["STATISTICS_MAXIMUM"],
                           "mean": round(st["STATISTICS_MEAN"], 4),
                           "stddev": round(st["STATISTICS_STDDEV"], 4),
                           "valid_percent": st["STATISTICS_VALID_PERCENT"]},
            "raster:spatial_resolution": abs(h["transform"][0])}
    if lay.kind == "scaled":
        band["raster:scale"] = lay.d["scale"]
        band["raster:offset"] = 0
        band["unit"] = lay.d["unit"]
        band["description"] = (f"{lay.title_short} in {lay.d['value_meaning']}: multiply by "
                               f"{lay.d['scale']} for {lay.d['unit']}. 0 is non-forested; "
                               f"{nodata} is outside the mapped area.")
    return band


def csv_columns(lay: Layer, rec: dict) -> list[dict]:
    meaning = {
        "VALUE": "The code stored in the GeoTIFF; join key to the raster.",
        "R": "LANDFIRE's display colour, red (0-255).",
        "G": "LANDFIRE's display colour, green (0-255).",
        "B": "LANDFIRE's display colour, blue (0-255).",
        "RED": "LANDFIRE's display colour, red (0-1).",
        "GREEN": "LANDFIRE's display colour, green (0-1).",
        "BLUE": "LANDFIRE's display colour, blue (0-1).",
    }
    lab = lay.d["label_field"]
    meaning[lab] = lay.fgdc.get("label_definition") or f"{lay.code} class name."
    meaning.update(EVT_COLUMNS if lay.id == "evt" else {})
    meaning.update({"METERS": "Canopy base height in metres, as text.",
                    "KGM3": "Canopy bulk density in kg/m^3, as text."} if lay.kind == "scaled" else {})
    if lay.id == "cc":
        meaning["CC_PERCENT"] = "The canopy cover class, as text (the class range in percent)."
    return [{"name": f, "description": meaning.get(f, f"LANDFIRE attribute {f}.")}
            for f in rec["csv"]["fields"]]


def classes_columns(lay: Layer, rec: dict) -> list[dict]:
    """The classes Parquet: VALUE, PIXELS, then the CSV's other columns."""
    cols = csv_columns(lay, rec)
    pixels = {"name": "PIXELS", "description": (
        "Cells of this class in the region's raster, from LANDFIRE's value attribute table "
        "(one cell is 30 m x 30 m, 900 m^2).")}
    return [c for c in cols if c["name"] == "VALUE"] + [pixels] + \
        [c for c in cols if c["name"] != "VALUE"]


EVT_COLUMNS = {
    "EVT_NAME": "Existing Vegetation Type name.",
    "LFRDB": "LF Reference Database (LFRDB) code.",
    "EVT_FUEL": "EVT fuel code.",
    "EVT_FUEL_N": "EVT fuel name.",
    "EVT_LF": "EVT lifeform.",
    "EVT_PHYS": "EVT physiognomy.",
    "EVT_GP": "EVT group code.",
    "EVT_GP_N": "EVT group name.",
    "SAF_SRM": "Society of American Foresters (SAF) cover type or Society for Range "
               "Management (SRM) rangeland cover type.",
    "EVT_ORDER": "EVT order (National Vegetation Classification).",
    "EVT_CLASS": "EVT class (National Vegetation Classification).",
    "EVT_SBCLS": "EVT subclass (National Vegetation Classification).",
}


def item_for(lay: Layer, rec: dict) -> dict:
    iid = lay.item_id(rec)
    h = rec["cog"]["header"]
    fg = rec["xml"]["fgdc"]
    rt = lay.region_title(rec)
    folder = f"{lay.id}/{iid}"
    props = {
        "title": f"{lay.title_short}, {rt} ({lay.version_label})",
        "description": (f"LANDFIRE {lay.version_label} {lay.title_short} for {rt}, 30 m, as a "
                        f"Cloud Optimized GeoTIFF of LANDFIRE's Int16 codes, with the attribute "
                        f"table and the FGDC metadata from the {rec['zip']['url'].rsplit('/', 1)[1]} "
                        "download."),
        "datetime": None,
        "start_datetime": lay.start,
        "end_datetime": lay.end,
        "created": iso_date(fg["pubdate"]),
        "updated": rec["converted"],
        "landfire:product": lay.code,
        "landfire:region": rec["region"],
        "landfire:version": f"{lay.version_label} ({lay.version_number})",
        "landfire:source_updated": http_date(rec["zip"]["last_modified"]),
        "proj:shape": h["shape"],
        "proj:transform": h["transform"],
        "proj:bbox": h["bounds"],
        "license": "CC0-1.0",
    }
    if h.get("epsg"):
        props["proj:code"] = f"EPSG:{h['epsg']}"
    else:
        props["proj:code"] = None
        props["proj:projjson"] = h["projjson"]
    data = {
        "href": lay.url(rec["cog"]["path"]),
        "type": COG,
        "roles": ["data"],
        "title": f"{lay.code} codes, {rt} (COG)",
        "description": ("LANDFIRE's GeoTIFF as a COG: the same Int16 codes, DEFLATE with "
                        f"predictor, 512 px tiles, internal overviews. Nodata is {int(h['nodata'])}."),
        "file:size": rec["cog"]["size"],
        "file:checksum": multihash(rec["cog"]["md5"]),
        "nodata": int(h["nodata"]),
        "bands": [band_for(lay, rec)],
        "classification:classes": classes_for(lay, rec),
    }
    renders = class_renders(lay, int(h["nodata"]))
    if renders:
        props["renders"] = renders
    assets = {
        "data": data,
        "classes": {
            "href": lay.url(rec["classes_parquet"]["path"]),
            "type": PARQUET,
            "roles": ["metadata"],
            "title": f"Classes present in {rt}, with pixel counts (Parquet)",
            "description": ("One row per code in the raster: LANDFIRE's value attribute table "
                            "(VALUE, cell count) joined to every column of the attribute CSV."),
            "file:size": rec["classes_parquet"]["size"],
            "file:checksum": multihash(rec["classes_parquet"]["md5"]),
            "table:row_count": rec["classes_parquet"]["rows"],
            "table:columns": classes_columns(lay, rec),
        },
        "attributes": {
            "href": lay.url(rec["csv"]["path"]),
            "type": "text/csv",
            "roles": ["metadata"],
            "title": f"LANDFIRE's attribute CSV for {lay.code} (as published)",
            "description": ("The CSV from the zip's CSV_Data folder, byte for byte: every "
                            f"{lay.code} code LANDFIRE defines, not only those in this region."),
            "file:size": rec["csv"]["size"],
            "file:checksum": multihash(rec["csv"]["md5"]),
            "table:columns": csv_columns(lay, rec),
        },
        "metadata": {
            "href": lay.url(rec["xml"]["path"]),
            "type": "application/xml",
            "roles": ["metadata"],
            "title": f"FGDC metadata, {fg['title']}",
            "description": "The zip's General_Metadata XML (FGDC CSDGM), byte for byte.",
            "file:size": rec["xml"]["size"],
            "file:checksum": multihash(rec["xml"]["md5"]),
        },
        "source": {
            "href": rec["zip"]["url"],
            "type": "application/zip",
            "roles": ["source"],
            "title": f"LANDFIRE's download zip, {rec['zip']['url'].rsplit('/', 1)[1]}",
            "description": ("The upstream zip this item was converted from: GeoTIFF, attribute "
                            "CSV, FGDC XML and region outline. Its MD5 is the one LANDFIRE's "
                            "download page lists."),
            "file:size": rec["zip"]["size"],
            "file:checksum": multihash(rec["zip"]["md5"]),
        },
    }
    return {
        "type": "Feature",
        "stac_version": "1.1.0",
        "stac_extensions": [EXT[k] for k in ("portolan", "file", "proj", "raster",
                                             "classification", "table")]
                           + ([EXT["render"]] if renders else []),
        "id": iid,
        "geometry": as_multipolygon(h["geometry"]),
        "bbox": h["bbox"],
        "properties": props,
        "links": [
            {"rel": "root", "href": "../../catalog.json", "type": "application/json",
             "title": "LANDFIRE fuels and vegetation"},
            {"rel": "parent", "href": "../collection.json", "type": "application/json",
             "title": lay.title},
            {"rel": "collection", "href": "../collection.json", "type": "application/json",
             "title": lay.title},
            {"rel": "license", "href": LICENSE_URL, "type": "text/html",
             "title": "CC0 1.0 Universal"},
            {"rel": "via", "href": lay.d["page"], "type": "text/html",
             "title": f"LANDFIRE's {lay.code} product page"},
            {"rel": "cite-as", "href": lay.doi_url, "type": "text/html", "title": lay.doi_title},
            {"rel": "alternate", "href": browser(f"{folder}/{iid}.json"), "type": "text/html",
             "title": "Open in the data browser"},
        ],
        "assets": assets,
        "collection": lay.id,
    }


def absolute_links(item: dict, rel_path: str) -> dict:
    base = f"{PUBLIC}/{rel_path}"
    row = dict(item)
    row["assets"] = {k: dict(a, href=urllib.parse.urljoin(base, a["href"]))
                     for k, a in item["assets"].items()}
    row["links"] = [{"rel": "self", "href": base, "type": "application/geo+json"}] + [
        dict(link, href=urllib.parse.urljoin(base, link["href"])) for link in item["links"]]
    return row


# -------------------------------------------------------------- collection

def as_multipolygon(geom: dict) -> dict:
    """Every footprint as a MultiPolygon. Alaska's is cut at the antimeridian
    into one; giving the others the same type keeps each items.parquet to one
    geometry type, which also makes rustac write it byte for byte the same on
    every run (it lists mixed types in an unordered set)."""
    if geom["type"] == "MultiPolygon":
        return geom
    if geom["type"] != "Polygon":
        raise SystemExit(f"unexpected footprint type {geom['type']}")
    return {"type": "MultiPolygon", "coordinates": [geom["coordinates"]]}


def union_bbox(boxes: list[list[float]]) -> list[float]:
    """The smallest bbox holding every box, antimeridian-aware.

    A box with west > east crosses 180 degrees (Alaska's Aleutians). When one
    does, longitudes are unwrapped to 0..360 east of the crossing, merged, and
    wrapped back, so the union starts at the crossing box's west edge."""
    south = min(b[1] for b in boxes)
    north = max(b[3] for b in boxes)
    if all(b[0] <= b[2] for b in boxes):
        return [min(b[0] for b in boxes), south, max(b[2] for b in boxes), north]
    spans = []
    for w, _, e, _ in boxes:
        if w > e:
            spans.append((w, e + 360))
        elif w < 0:
            spans.append((w + 360, e + 360))
        else:
            spans.append((w, e))
    west, east = min(s[0] for s in spans), max(s[1] for s in spans)
    if east - west >= 360:
        return [-180.0, south, 180.0, north]
    return [round(west - 360 if west > 180 else west, 6), south,
            round(east - 360 if east > 180 else east, 6), north]


def legend(lay: Layer, rendering: str) -> list[dict]:
    """The legend entries of one rendering: classes or groups present on the overview."""
    ov = lay.overviews[rendering]
    present = set(ov["values"])
    classes = lay.all_classes()
    if rendering == "landfire":
        return [{"value": v, "label": lay.label(row),
                 "color": "#" + styles.hex_colour(row["R"], row["G"], row["B"])}
                for v, row in classes.items() if v in present]
    out: dict[str, str] = {}
    for v, row in classes.items():
        if v in present:
            label, colour = styles.group_of(lay.id, v, row)
            out.setdefault(label, colour)
    order = [g[2] for g in styles.GROUPINGS[lay.id].get("ranges", [])] or \
        [g[0] for g in styles.GROUPINGS[lay.id]["values"]]
    return [{"label": k, "color": out[k]} for k in order if k in out]


def style_for(lay: Layer, r: dict) -> dict:
    ov = lay.overviews[r["name"]]
    entries = legend(lay, r["name"])
    shown = ", ".join(e["label"] for e in entries[:8]) + (
        f" and {len(entries) - 8} more" if len(entries) > 8 else "")
    return {
        "version": 8,
        "name": f"{lay.code}: {r['title']}",
        "metadata": {
            "portolan:description": (
                f"{lay.title_short}, {r['title'].lower() if r['name'] != 'landfire' else 'in LANDFIRE colours'}, "
                f"from the collection's RGBA overview COG ({len(entries)} legend entries: "
                f"{shown}). No data is transparent. Needs maplibre-cog-protocol for cog:// "
                "sources."),
            "portolan:legend": entries if len(entries) <= 60 else [],
        },
        "sources": {
            "basemap": {
                "type": "raster", "tileSize": 256,
                "attribution": "Esri, HERE, Garmin, (c) OpenStreetMap contributors",
                "tiles": ["https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/"
                          "World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}"],
            },
            "landfire": {
                "type": "raster", "tileSize": 256,
                "url": f"cog://{lay.url(ov['path'])}",
                "attribution": "LANDFIRE (USGS, USDA Forest Service), CC0",
            },
        },
        "layers": [
            {"id": "basemap", "type": "raster", "source": "basemap"},
            {"id": "landfire", "type": "raster", "source": "landfire",
             "paint": {"raster-resampling": "nearest", "raster-opacity": 0.9}},
        ],
    }


def overview_asset(lay: Layer, r: dict) -> dict:
    ov = lay.overviews[r["name"]]
    entries = legend(lay, r["name"])
    about = ("Every class in LANDFIRE's own colour, from the R, G, B columns of the attribute "
             "CSV." if r["name"] == "landfire" else styles.GROUPINGS[lay.id]["about"])
    asset = {
        "href": lay.url(ov["path"]),
        "type": COG,
        "roles": ["overview", "visual"],
        "title": f"Overview: {r['title']}",
        "description": (f"{about} CONUS, Alaska and Hawaii on one Web Mercator grid at about "
                        "611 m (zoom 8), nearest-neighbour from the 30 m COGs, as an 8-bit RGBA "
                        "COG (transparent where there is no data). It is a picture of the data: "
                        "read codes from the items. The westernmost Aleutians, west of the 180th "
                        "meridian (about 172 E to 180), are "
                        "not on it. Built by `tools/make_overview.py`."),
        "file:size": ov["size"],
        "file:checksum": multihash(ov["md5"]),
        "proj:code": "EPSG:3857",
        "proj:shape": ov["shape"],
        "proj:transform": ov["transform"],
        "start_datetime": lay.start,
        "end_datetime": lay.end,
        "raster:spatial_resolution": round(ov["transform"][0], 6),
        "bands": [{"name": n, "data_type": "uint8"} for n in ("red", "green", "blue", "alpha")],
    }
    if len(entries) <= 60:
        asset["landfire:legend"] = entries
    return asset


def collection_desc(lay: Layer) -> str:
    abstract = lay.fgdc["abstract"].split(". ")[0].rstrip(".") + "."
    return (f"LANDFIRE {lay.version_label} ({lay.version_number}) {lay.title_short} for the "
            "conterminous United States, Alaska and Hawaii, 30 m. In LANDFIRE's words: "
            f"\"{abstract}\" One item per region holds the codes as a Cloud Optimized GeoTIFF, "
            "converted losslessly from LANDFIRE's zip, with the class dictionary "
            "(`classification:classes`), LANDFIRE's attribute CSV, a Parquet table of the classes "
            "present and the FGDC metadata. `items.parquet` indexes the items. Read the "
            "[agent guide](AGENTS.md) before you query: each region has its own Albers "
            "projection.")


def collection_for(lay: Layer, layers: list[Layer], thumb: Path) -> dict:
    rend = styles.renderings(lay.id)
    assets = {
        "items": {"href": "./items.parquet", "type": PARQUET, "roles": ["collection-mirror"],
                  "title": "Item index (stac-geoparquet)",
                  "description": "Every item of this collection, one row per item."},
        "thumbnail": {"href": "./thumbnail.png", "type": "image/png", "roles": ["thumbnail"],
                      "title": f"Thumbnail: {styles.FRAMES[lay.id][3]}",
                      "description": ("The default overview over the Esri World Light Gray "
                                      f"canvas, framed on {styles.FRAMES[lay.id][3]}."),
                      "file:size": thumb.stat().st_size,
                      "file:checksum": multihash(md5_file(thumb))},
    }
    for r in rend:
        assets[f"overview-{r['name']}"] = overview_asset(lay, r)
        assets[f"style-{r['name']}"] = {
            "href": f"./styles/{r['name']}.json", "type": "application/vnd.mapbox.style+json",
            "roles": ["style", "default"] if r["default"] else ["style"],
            "title": r["title"],
            "description": f"MapLibre style over overview-{r['name']}.tif.",
        }
    item_links = [{"rel": "item", "href": f"./{lay.item_id(rec)}/{lay.item_id(rec)}.json",
                   "type": "application/geo+json",
                   "title": f"{lay.region_title(rec)} ({rec['region']})"} for rec in lay.items]
    related = [{"rel": "related", "href": f"../{o.id}/collection.json", "type": "application/json",
                "title": o.title} for o in layers if o.id != lay.id]
    return {
        "type": "Collection",
        "stac_version": "1.1.0",
        "stac_extensions": [EXT[k] for k in ("portolan", "item_assets", "file", "proj", "raster",
                                             "classification", "sci", "contacts")],
        "id": lay.id,
        "title": lay.title,
        "description": collection_desc(lay),
        "keywords": ["LANDFIRE", "wildland fire", "fuels" if lay.d["theme"] == "Fuel"
                     else "vegetation", lay.code, lay.title_short.split(" (")[0],
                     "United States", "Alaska", "Hawaii", "30 m", lay.version_label],
        "license": "CC0-1.0",
        "providers": [
            {"name": "LANDFIRE (U.S. Geological Survey EROS and USDA Forest Service)",
             "roles": ["producer", "licensor"], "url": LANDFIRE,
             "description": ("LANDFIRE, a program of the U.S. Department of the Interior and "
                             "the USDA Forest Service; the data are produced at the USGS Earth "
                             "Resources Observation and Science (EROS) Center, Sioux Falls, SD, "
                             "per the FGDC metadata. Distributes the zips on its Full Extent "
                             "Downloads page.")},
            {"name": "Portolan Mirrors", "roles": ["host", "processor"], "url": HOSTING,
             "email": CONTACT,
             "description": ("Converts LANDFIRE's GeoTIFFs to COGs, and hosts them with the "
                             "attribute tables, FGDC metadata, overviews, item index and "
                             "documentation.")},
        ],
        "contacts": [{"name": "Portolan Mirrors", "organization": "Portolan Mirrors",
                      "roles": ["maintainer"], "emails": [{"value": CONTACT}]}],
        "extent": {"spatial": {"bbox": [union_bbox([rec["cog"]["header"]["bbox"] for rec in lay.items])]},
                   "temporal": {"interval": [[lay.start, lay.end]]}},
        "updated": lay.updated,
        "landfire:source_updated": lay.source_updated,
        "landfire:version": f"{lay.version_label} ({lay.version_number})",
        "sci:doi": lay.doi,
        "sci:citation": lay.citation,
        "item_assets": {
            "data": {"type": COG, "roles": ["data"], "title": f"{lay.code} codes (COG)",
                     "classification:classes": list(class_entries(lay).values())},
            "classes": {"type": PARQUET, "roles": ["metadata"],
                        "title": "Classes present, with pixel counts (Parquet)"},
            "attributes": {"type": "text/csv", "roles": ["metadata"],
                           "title": "LANDFIRE's attribute CSV"},
            "metadata": {"type": "application/xml", "roles": ["metadata"],
                         "title": "FGDC metadata"},
            "source": {"type": "application/zip", "roles": ["source"],
                       "title": "LANDFIRE's download zip"},
        },
        "links": [
            {"rel": "root", "href": "../catalog.json", "type": "application/json",
             "title": "LANDFIRE fuels and vegetation"},
            {"rel": "parent", "href": "../catalog.json", "type": "application/json",
             "title": "LANDFIRE fuels and vegetation"},
            *doc_links(),
            {"rel": "license", "href": LICENSE_URL, "type": "text/html",
             "title": "CC0 1.0 Universal"},
            {"rel": "via", "href": lay.d["page"], "type": "text/html",
             "title": f"LANDFIRE's {lay.code} product page"},
            {"rel": "via", "href": DOWNLOADS, "type": "text/html",
             "title": "LANDFIRE Full Extent Downloads"},
            {"rel": "cite-as", "href": lay.doi_url, "type": "text/html", "title": lay.doi_title},
            *([{"rel": "describedby", "href": lay.d["reference"]["href"], "type": "text/html",
                "title": lay.d["reference"]["title"]}] if lay.d.get("reference") else []),
            *item_links,
            *related,
            *nav_links(f"{lay.id}/collection.json"),
        ],
        "assets": assets,
    }


# -------------------------------------------------------------------- docs

def region_table(lay: Layer) -> str:
    rows = ["| Item | Region | COG size | Grid (rows x columns) | Nodata | Classes present "
            "| Mapped cells |",
            "|---|---|---|---|---|---|---|"]
    for rec in lay.items:
        h = rec["cog"]["header"]
        mapped = sum(r["PIXELS"] for r in rec["classes"])
        iid = lay.item_id(rec)
        rows.append(f"| [`{iid}`]({browser(f'{lay.id}/{iid}/{iid}.json')}) | "
                    f"{lay.region_title(rec)} | {gb(rec['cog']['size'])} | "
                    f"{fmt_int(h['shape'][0])} x {fmt_int(h['shape'][1])} | "
                    f"{int(h['nodata'])} | {len(rec['classes'])} | {fmt_int(mapped)} |")
    return "\n".join(rows)


def top_classes(lay: Layer, n: int = 10) -> str:
    px = lay.pixels()
    total = sum(px.values())
    classes = lay.all_classes()
    rows = ["| Code | Class | Share of mapped cells (all regions) |", "|---|---|---|"]
    for v, c in sorted(px.items(), key=lambda kv: -kv[1])[:n]:
        name = lay.label(classes[v])
        d = lay.definition(classes[v])
        if d and d != name:
            name = f"{name}: {d}"
        rows.append(f"| {v} | {name} | {100 * c / total:.1f}% |")
    return "\n".join(rows)


def point_recipe(lay: Layer) -> str:
    lon, lat, place = POINT
    return f"""```python
import duckdb
import rasterio
from rasterio.warp import transform

lon, lat = {lon}, {lat}  # {place}
con = duckdb.connect()
con.execute("INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs")
# The item whose footprint holds the point, from the stac-geoparquet index.
href = con.execute(\"\"\"
    SELECT assets.data.href, assets.classes.href
    FROM read_parquet('{lay.items_url}')
    WHERE ST_Contains(geometry, ST_Point(?, ?))
\"\"\", [lon, lat]).fetchone()
with rasterio.open(href[0]) as ds:
    (x,), (y,) = transform("EPSG:4326", ds.crs, [lon], [lat])
    code = int(next(ds.sample([(x, y)]))[0])
cur = con.execute(
    "SELECT * EXCLUDE (R, G, B, RED, GREEN, BLUE) FROM read_parquet(?) WHERE VALUE = ?",
    [href[1], code])
print(dict(zip([d[0] for d in cur.description], cur.fetchone())))
```

It prints the attribute row of the code at that cell:

<!-- output -->
```text
{lay.point_output}
```{point_meaning(lay)}"""


def point_meaning(lay: Layer) -> str:
    """What the sampled code means, from LANDFIRE's FGDC definition, if it has one."""
    row = lay.all_classes()[lay.point_code]
    d = lay.definition(row)
    if not d or d == lay.label(row):
        return ""
    return (f"\n\nCode {lay.point_code} is `{lay.label(row)}`: \"{d}\" (LANDFIRE's FGDC "
            "metadata; the same text is the class's `description` in `classification:classes`).")


def collection_readme(lay: Layer, layers: list[Layer]) -> str:
    fg = lay.fgdc
    rend = styles.renderings(lay.id)
    scaled = (f"\n\nThe stored value is {lay.d['value_meaning']}: multiply by {lay.d['scale']} "
              f"for {lay.d['unit']} (the band's `raster:scale`). 0 is non-forested."
              if lay.kind == "scaled" else "")
    ref = (f" The class definitions follow [{lay.d['reference']['title']}]"
           f"({lay.d['reference']['href']})." if lay.d.get("reference") else "")
    return f"""# {lay.title}

{nav_line(f'{lay.id}/collection.json')}

{fg['abstract']}

LANDFIRE is a program of the U.S. Department of the Interior and the USDA Forest Service;
the USGS EROS Center produces the data. This collection mirrors LANDFIRE's
[{lay.code} product]({lay.d['page']}) from the [Full Extent Downloads]({DOWNLOADS}) page:
{lay.version_label} (version {lay.version_number}), published {iso_date(fg['pubdate'])[:10]}
according to the FGDC metadata, which states the update frequency as "{fg['update']}".{ref}
See the [agent guide](AGENTS.md) for join keys, projections and recipes.

## Items

One item per region, each from one LANDFIRE zip, converted to a Cloud Optimized GeoTIFF
of the same 30 m Int16 codes. The counts below are generated from LANDFIRE's value
attribute tables by `tools/build_catalog.py`.

{region_table(lay)}

## Schema

Band 1 holds the {lay.code} code (Int16). The cells outside the mapped area hold the nodata
value, which differs by region: see the table above and each item's `nodata`.{scaled} Each item's data asset lists every code present in that region in
`classification:classes`, with LANDFIRE's class name and display colour, and each item
carries three tables:

- `classes`: Parquet, one row per code present, with `PIXELS` (the cell count) and every
  column of LANDFIRE's CSV;
- `attributes`: LANDFIRE's attribute CSV as published, every code LANDFIRE defines;
- `metadata`: the FGDC XML from the zip.

The most common classes across the three regions (generated):

{top_classes(lay)}

## Quickstart

The {lay.code} code and its attribute row at one point:

{point_recipe(lay)}

## Maps

{chr(10).join(f"- `styles/{r['name']}.json`{' (default)' if r['default'] else ''}: {r['title']}." for r in rend)}

The styles draw the RGBA overview COGs (about 611 m) over a light basemap. The overviews are
pictures; read codes from the 30 m items.

## Known limitations

{known_issues(lay)}

## License

CC0 1.0. The FGDC metadata states: "{fg['useconst']}" Following the citation model on
LANDFIRE's [FAQ page]({FAQ}), cite this layer as: {lay.citation}

## Provenance

Each item's `source` asset is LANDFIRE's zip, checked against the MD5 the download page
lists. `tools/convert.py` copies the GeoTIFF to a COG with `gdal_translate -of COG`
(DEFLATE, predictor 2, 512 px tiles, nearest-neighbour overviews) and checks that GDAL's
band checksum of the COG equals that of the source.{remap_note(lay)} The attribute CSV and FGDC
XML are copied byte for byte. Tracking issue: [portolan-data#125]({ISSUE}).
"""


def remap_note(lay: Layer) -> str:
    """The items whose source had tiles missing, read as its nodata, that the COG
    writes as -9999; empty when there are none."""
    notes = [f" In `{lay.item_id(rec)}`, {fmt_int(rec['source_nodata_pixels'])} cells missing "
             f"from LANDFIRE's GeoTIFF (they read as {UPSTREAM_NODATA}, its declared nodata) are "
             "written as -9999, so that COG's band checksum differs from the source's; the "
             "conversion checked instead that every value's cell count in the COG equals the "
             "attribute table's."
             for rec in lay.items
             if rec.get("source_nodata_pixels") and int(rec["cog"]["header"]["nodata"]) == -9999]
    return "".join(notes)


SHARED_ISSUES = [
    "- LANDFIRE's CONUS and Hawaii GeoTIFFs declare nodata 32767, but the cells outside the "
    "mapped area hold -9999 (\"Fill-NoData\" in the attribute table); their COGs declare "
    "-9999. The Alaska GeoTIFFs declare -32768, which their outside cells hold, and their COGs "
    "keep it. So nodata differs by region: read it from the item.",
    "- The rasters are Int16, which a GeoTIFF colour table cannot cover, so the COGs carry "
    "no palette. The colours are in `classification:classes` (`color_hint`), the CSV, "
    "the styles and each item's `renders` (one discrete colormap per style).",
    "- Each region has its own Albers equal-area projection (NAD83); Hawaii's has no EPSG "
    "code, so its items give `proj:projjson`.",
    "- The overviews leave out the westernmost Aleutians, west of the 180th meridian (about "
    "172 E to 180). The items keep them.",
]


def layer_issues(lay: Layer) -> list[str]:
    """The known issues of this layer alone (the shared ones are in SHARED_ISSUES)."""
    out = []
    note = remap_note(lay).strip()
    if note:
        out.append(f"- {note}")
    caveat = re.search(r"Disturbances that occurred after the end of the \d{4} fiscal year are "
                       r"not accounted for[^.]*\.", lay.fgdc["abstract"])
    if caveat:
        out.append(f"- LANDFIRE: \"{caveat.group(0)}\" (FGDC abstract.)")
    if lay.id == "cc":
        out.append("- The FGDC metadata defines `CC_PERCENT` as \"Display attribute. Canopy height "
                   "meters * 10 (midpoints)\", which does not match the column: it holds the "
                   "canopy cover class (for example \"Tree Cover >= 10 and < 20%\"). The value is "
                   "the class midpoint in percent (15 for 10 to under 20%). The FGDC value "
                   "definitions also give \"Non-Forested\" as \"5%\"; this catalog does not "
                   "publish them as class descriptions.")
    if lay.id == "evt":
        out.append("- The attribute CSV is LANDFIRE's national EVT list, so it holds types "
                   "from every region; the `classes` table holds only the types present.")
    if lay.id in ("cbh", "cbd"):
        out.append("- LANDFIRE's colour for code 0 (non-forested) is black, so the `landfire` "
                   "style reads dark where there is no forest; the default `bands` style "
                   "draws it grey.")
    return out


def known_issues(lay: Layer) -> str:
    return "\n".join(SHARED_ISSUES + layer_issues(lay))


def group_sql(lay: Layer) -> str:
    """Area per group of the default grouping, in CONUS, from the classes table."""
    g = styles.GROUPINGS[lay.id]
    conus = lay.url(lay.items[0]["classes_parquet"]["path"])
    if "ranges" in g:
        cases = "\n".join(f"            WHEN VALUE BETWEEN {lo} AND {hi} THEN '{label}'"
                          for lo, hi, label, _ in g["ranges"])
        expr = f"CASE\n{cases}\n            ELSE 'other' END"
    else:
        expr = f'"{g["field"]}"'
    return f"""```sql
INSTALL httpfs; LOAD httpfs;
SELECT {expr} AS "group",
       round(sum(PIXELS) * 900 / 1e6) AS km2,
       round(100 * sum(PIXELS) / sum(sum(PIXELS)) OVER (), 1) AS pct
FROM read_parquet('{conus}')
GROUP BY ALL ORDER BY km2 DESC;
```"""


def scaled_sql(lay: Layer) -> str:
    """The mean of forested cells below the open-ended top class, and that class's
    share: the top code (CBH 100, CBD 45) means "at least", so counting it at its
    lower bound would understate the mean."""
    if lay.kind != "scaled":
        return ""
    conus = lay.url(lay.items[0]["classes_parquet"]["path"])
    top_value, top_row = max(lay.all_classes().items())
    top = lay.label(top_row)
    return f"""

Code {top_value} is open-ended (LANDFIRE's "{top}"), so no mean over all forested cells is
exact. This gives the mean of the forested cells below it, in {lay.d['unit']} (code times
`raster:scale` {lay.d['scale']}), and the share of forested cells in code {top_value}, in CONUS:

```sql
INSTALL httpfs; LOAD httpfs;
SELECT round(sum(VALUE * PIXELS) FILTER (WHERE VALUE < {top_value})
             / sum(PIXELS) FILTER (WHERE VALUE < {top_value}) * {lay.d['scale']}, 3) AS mean_below_top,
       round(100 * sum(PIXELS) FILTER (WHERE VALUE = {top_value}) / sum(PIXELS), 1) AS pct_top
FROM read_parquet('{conus}')
WHERE VALUE > 0;
```"""


def derived_sql(lay: Layer) -> str:
    """EVC and EVH codes carry their value: the hundreds digit is the life form and
    the rest the cover (percent) or height (metres for trees, decimetres for shrubs
    and herbs), as LANDFIRE's class names state (for example 221 is "Shrub Height =
    2.1 meters"). The recipe decodes them and averages by life form in CONUS."""
    if lay.id not in ("evc", "evh"):
        return ""
    conus = lay.url(lay.items[0]["classes_parquet"]["path"])
    if lay.id == "evc":
        value, unit, note = "VALUE % 100", "pct", ("the cover in percent is the code less "
                                                  "100, 200 or 300")
    else:
        value, unit, note = ("CASE WHEN VALUE < 200 THEN VALUE - 100 ELSE (VALUE % 100) / 10.0 END",
                             "m", "tree height in metres is the code less 100; shrub and herb "
                             "height in metres is the code less 200 or 300, divided by 10")
    open_ended = sorted(v for v, row in lay.all_classes().items()
                        if 101 <= v <= 399 and ">=" in row["CLASSNAMES"])
    named = ", ".join(f"{v} (\"{lay.all_classes()[v]['CLASSNAMES']}\")" for v in open_ended)
    excluded = ", ".join(str(v) for v in open_ended) or "-1"
    return f"""

Codes 101 to 399 carry the value itself ({note}; LANDFIRE's class names, such as
`{lay.all_classes()[221]['CLASSNAMES']}` for 221, state it). Open-ended codes have no exact
value: {named}. The area-weighted mean by life form in CONUS leaves them out and gives their
share:

```sql
INSTALL httpfs; LOAD httpfs;
SELECT CASE VALUE // 100 WHEN 1 THEN 'tree' WHEN 2 THEN 'shrub' ELSE 'herb' END AS lifeform,
       round(sum(({value}) * PIXELS) FILTER (WHERE VALUE NOT IN ({excluded}))
             / sum(PIXELS) FILTER (WHERE VALUE NOT IN ({excluded})), 1) AS mean_{unit},
       round(100 * coalesce(sum(PIXELS) FILTER (WHERE VALUE IN ({excluded})), 0)
             / sum(PIXELS), 1) AS pct_open_ended,
       round(sum(PIXELS) * 900 / 1e6) AS km2
FROM read_parquet('{conus}')
WHERE VALUE BETWEEN 101 AND 399
GROUP BY ALL ORDER BY lifeform;
```"""


def decoding(lay: Layer) -> str:
    lab = lay.d["label_field"]
    g = styles.GROUPINGS[lay.id]
    lines = [f"- The class name is the `{lab}` column of the classes Parquet and the CSV, "
             f"joined on `VALUE`; `classification:classes` on each item's data asset carries "
             f"it as `title`."]
    if lay.d.get("fgdc_definitions"):
        lines.append("- Each class's `description` is LANDFIRE's FGDC definition of the fuel "
                     f"model; {lay.d['reference']['title']} ({lay.d['reference']['href']}) "
                     "defines the models.")
    if lay.kind == "scaled":
        lines.append(f"- The code is {lay.d['value_meaning']}: `code * {lay.d['scale']}` is "
                     f"{lay.d['unit']}; 0 is non-forested.")
    if lay.id == "evt":
        lines.append("- Coarser columns, with their FGDC definitions: `EVT_LF` (\"EVT lifeform.\"), "
                     "`EVT_PHYS` (\"EVT physiognomy.\"), `EVT_GP_N` (\"EVT group name.\"), "
                     "`EVT_FUEL` and `EVT_FUEL_N` (\"EVT fuel code.\", \"EVT fuel name.\") and "
                     "`SAF_SRM` (\"Crosswalk to Society of American Foresters and Society of "
                     "Range Management cover types.\").")
    lines.append(f"- The `{g['name']}` style groups the codes: {g['about']}")
    lines.append("- Classes present per region: " + ", ".join(
        f"{rec['region']} {len(rec['classes'])}" for rec in lay.items) + ".")
    return "\n".join(lines)


RELATED = {
    "fbfm40": ("fbfm13", "the same surface fuels in Anderson's 13 models"),
    "fbfm13": ("fbfm40", "the same surface fuels in Scott and Burgan's 40 models"),
    "cbh": ("cbd", "canopy bulk density, the other crown fire input"),
    "cbd": ("cbh", "canopy base height, the other crown fire input"),
    "cc": ("evc", "existing vegetation cover, by life form"),
    "evt": ("fbfm40", "the fuel models; its FGDC abstract says non-disturbed fuels keep "
                      "the LF 2016 Remap vegetation assignment"),
    "evc": ("evh", "the height of the same life forms"),
    "evh": ("evc", "the cover of the same life forms"),
}


def related(lay: Layer) -> str:
    """The closest sibling layer and why; all eight share a grid per region."""
    other, why = RELATED[lay.id]
    return (f"[`{other}`](../{other}/collection.json) holds {why}. Every layer in the "
            f"[catalog](../README.md) shares {lay.code}'s grid in each region, so one cell "
            "index reads the same place in all eight.")


def collection_agents(lay: Layer) -> str:
    g = styles.GROUPINGS[lay.id]
    return f"""# Agent guide: {lay.title}

{nav_line(f'{lay.id}/collection.json')}

The files, keys, projections and quirks every layer shares are in the
[catalog agent guide](../AGENTS.md); the [README](README.md) has the point quickstart.
This guide covers what is particular to {lay.code}. In LANDFIRE's words (FGDC abstract):
"{lay.fgdc['abstract'].split('. ')[0].removeprefix(f"LANDFIRE's {lay.version_label.replace('LF ', '')} Update ({lay.version_label}) ").rstrip('.')}."

## Decoding {lay.code}

{decoding(lay)}

## Recipe: area by {g['name']} in CONUS

{group_sql(lay)}{scaled_sql(lay)}{derived_sql(lay)}

## Quirks of this layer

{chr(10).join(layer_issues(lay)) or '- None beyond the shared ones.'}

## Related collections

{related(lay)}
"""


# -------------------------------------------------------------------- root

def root_catalog(layers: list[Layer]) -> dict:
    return {
        "type": "Catalog",
        "stac_version": "1.1.0",
        "stac_extensions": [PORTOLAN_SCHEMA],
        "id": "landfire",
        "title": "LANDFIRE fuels and vegetation",
        "description": (
            f"LANDFIRE {layers[0].version_label} wildland fuel and vegetation layers for the "
            "conterminous United States, Alaska and Hawaii, 30 m, as Cloud Optimized GeoTIFFs "
            "with LANDFIRE's class dictionaries: the Scott and Burgan and Anderson fire behavior "
            "fuel models, canopy base height, bulk density and cover, and existing vegetation "
            "type, cover and height. LANDFIRE is a program of the U.S. Department of the "
            "Interior and the USDA Forest Service. This mirror converts LANDFIRE's zips and "
            "hosts the COGs on Source Cooperative. See the [agent guide](AGENTS.md)."),
        "updated": max(lay.updated for lay in layers),
        "links": [
            {"rel": "root", "href": "./catalog.json", "type": "application/json",
             "title": "LANDFIRE fuels and vegetation"},
            {"rel": "self", "href": f"{PUBLIC}/catalog.json", "type": "application/json"},
            *doc_links(),
            *[{"rel": "child", "href": f"./{lay.id}/collection.json", "type": "application/json",
               "title": lay.title} for lay in layers],
            {"rel": "license", "href": LICENSE_URL, "type": "text/html",
             "title": "CC0 1.0 Universal"},
            {"rel": "via", "href": DOWNLOADS, "type": "text/html",
             "title": "LANDFIRE Full Extent Downloads"},
            {"rel": "icon", "href": "./_assets/logo.png", "type": "image/png",
             "title": "Portolan Mirrors logo (the host's)"},
            *nav_links("catalog.json"),
        ],
    }


def collections_table(layers: list[Layer]) -> str:
    rows = ["| Collection | Theme | Docs |", "|---|---|---|"]
    for lay in layers:
        rows.append(f"| [{lay.title}]({browser(f'{lay.id}/collection.json')}) | "
                    f"{lay.d['theme']} | [README]({lay.id}/README.md), "
                    f"[agent guide]({lay.id}/AGENTS.md) |")
    return "\n".join(rows)


def fgdc_sentence(lay: Layer, phrase: str) -> str:
    """The sentence of the FGDC purpose that contains ``phrase``, quoted whole."""
    for sentence in re.split(r"(?<=\.) (?=[A-Z])", lay.fgdc["purpose"]):
        if phrase in sentence:
            return sentence
    raise SystemExit(f"the FGDC purpose has no sentence with {phrase!r}")


def root_readme(layers: list[Layer]) -> str:
    lay = layers[0]
    return f"""# LANDFIRE fuels and vegetation

{nav_line('catalog.json')}

[LANDFIRE]({LANDFIRE}) maps the vegetation and wildland fuels of the United States at 30 m:
which fuel model carries a surface fire at a place, how high the canopy starts and how dense
it is, and what vegetation grows there. LANDFIRE is a program of the U.S. Department of the
Interior and the USDA Forest Service, produced at the USGS EROS Center. Its FGDC metadata
states the purpose: "{fgdc_sentence(lay, 'designed to facilitate')}" and "{fgdc_sentence(lay, 'principal purposes')}"

This catalog mirrors eight {lay.version_label} (version {lay.version_number}) layers for the
conterminous United States (CONUS), Alaska and Hawaii from LANDFIRE's
[Full Extent Downloads]({DOWNLOADS}). LANDFIRE distributes each layer and region as a zip;
this mirror converts each GeoTIFF to a Cloud Optimized GeoTIFF with the same codes, so a
reader can sample a point or a window over HTTP without the multi-gigabyte download, and
keeps LANDFIRE's attribute CSV, a Parquet table of the classes present and the FGDC metadata
beside it. See the [agent guide](AGENTS.md) for recipes.

{collections_table(layers)}

## Use and limits

LANDFIRE's metadata: "{fgdc_sentence(lay, 'applicability of products varies')}" It names national and regional strategic
planning and planning for large sub-regional landscapes as the intended uses, and asks managers
to evaluate the products against the scale of their own needs. The fuel layers reflect
disturbances to the end of fiscal year {lay.year} (September 30, {lay.year}).

## License

CC0 1.0. The FGDC metadata of every layer states: "{lay.fgdc['useconst']}"

## How this mirror stays current

The FGDC metadata gives LANDFIRE's update frequency as "{lay.fgdc['update']}". A weekly GitHub Actions job reads the download
page and the headers of each mirrored zip, and opens an issue in the
[source repository]({REPO}) when a newer version or a changed zip appears; a maintainer then
reruns the conversion. See the repository README.
"""


def root_agents(layers: list[Layer]) -> str:
    lon, lat, place = POINT
    fb = next(lay for lay in layers if lay.id == "fbfm40")
    ids = [lay.id for lay in layers]
    return f"""# Agent guide: LANDFIRE fuels and vegetation

{nav_line('catalog.json')}

Eight collections, one per LANDFIRE layer: {', '.join(f'`{i}`' for i in ids)}. Each has three
items, one per region (`<layer>-conus`, `<layer>-ak`, `<layer>-hi`), and an `items.parquet`
index at `{PUBLIC}/<layer>/items.parquet`. Read each collection's agent guide for its codes.

## The fuel model at a point

The Scott and Burgan fuel model (FBFM40) at {place}, with its attribute row. The index finds
the region, and the point is transformed into that region's Albers CRS before sampling:

{point_recipe(fb)}

## Every layer at a point

The same cell in all eight layers: the layers of one region share one grid.

```python
import rasterio
from rasterio.warp import transform

lon, lat = {lon}, {lat}
base = "{PUBLIC}"
for layer in {ids!r}:
    url = f"{{base}}/{{layer}}/{{layer}}-conus/{fb.version}_{{layer.upper()}}_CONUS.tif"
    with rasterio.open(url) as ds:
        (x,), (y,) = transform("EPSG:4326", ds.crs, [lon], [lat])
        print(layer, int(next(ds.sample([(x, y)]))[0]))
```

## Files and keys

- `<layer>/items.parquet`: one row per region (`landfire:region` CONUS, AK, HI).
  `assets.data.href` is the COG, `assets.classes.href` the classes table (one row per code
  present, with `PIXELS`), `assets.attributes.href` LANDFIRE's CSV, `assets.metadata.href`
  the FGDC XML.
- Raster band 1 holds the layer's Int16 code. Join key: the code equals `VALUE` in the
  classes Parquet and in the CSV. Each item's data asset lists its codes in
  `classification:classes`.
- CBH and CBD store scaled integers (metres x 10, kg/m^3 x 100); the band's `raster:scale`
  converts.

## Projection

Each region has its own CRS, an Albers equal-area conic on NAD83 with 30 m cells, shared by
all eight layers. Transform a point into the COG's CRS before you sample, as the recipes do;
do not assume EPSG:5070 for Alaska or Hawaii. The CONUS grid is
{fmt_int(fb.items[0]['cog']['header']['shape'][0])} x {fmt_int(fb.items[0]['cog']['header']['shape'][1])} cells: read windows or overviews, never the whole band.

## Quirks

{chr(10).join(SHARED_ISSUES)}

## All 24 items in one query

```sql
INSTALL httpfs; LOAD httpfs;
SELECT collection, id, "landfire:region", assets.data."file:size" AS bytes
FROM read_parquet([{', '.join(repr(f'{PUBLIC}/{i}/items.parquet') for i in ids)}], union_by_name = true)
ORDER BY collection, id;
```

## Provenance

`tools/convert.py` (download, MD5 check, COG, band checksum check), `tools/make_overview.py`
(overviews, thumbnails, point samples) and `tools/build_catalog.py` (every document here) in
[{REPO}]({REPO}); see its AGENTS.md. Source: LANDFIRE's
[Full Extent Downloads]({DOWNLOADS}).
"""


# ------------------------------------------------------------------- build

def build(from_published: bool = False) -> list[Layer]:
    import rustac

    if from_published:
        download_published()
    state = json.loads(STATE_FILE.read_text())
    problems = state_problems(state)
    if problems:
        raise SystemExit(f"{STATE_FILE}: {problems[:6]}")
    layers_def = upstream.load_layers()
    layers = [Layer(lay, layers_def, state) for lay in layers_def["layers"]]
    for lay in layers:
        cdir = CATALOG / lay.id
        for sub in cdir.iterdir() if cdir.exists() else []:
            if sub.is_dir() and sub.name != "styles":
                shutil.rmtree(sub)
        rows = []
        for rec in lay.items:
            item = item_for(lay, rec)
            rel = f"{lay.id}/{item['id']}/{item['id']}.json"
            dump(CATALOG / rel, item)
            rows.append(absolute_links(item, rel))
        if len(rows) != len(layers_def["regions"]):
            raise SystemExit(f"{lay.id}: {len(rows)} items")
        rows.sort(key=lambda r: r["id"])
        rustac.write_sync(str(cdir / "items.parquet"), rows)
        rend = styles.renderings(lay.id)
        for r in rend:
            dump(cdir / "styles" / f"{r['name']}.json", style_for(lay, r))
        write_text(cdir / "README.md", collection_readme(lay, layers))
        write_text(cdir / "AGENTS.md", collection_agents(lay))
        thumb = cdir / "thumbnail.png"
        if not thumb.exists() or md5_file(thumb) != lay.thumb["md5"]:
            raise SystemExit(f"{thumb} is not the recorded thumbnail; run tools/make_overview.py")
        coll = collection_for(lay, layers, thumb)
        pq = cdir / "items.parquet"
        coll["assets"]["items"].update({"file:size": pq.stat().st_size,
                                        "file:checksum": multihash(md5_file(pq))})
        for r in rend:
            sp = cdir / "styles" / f"{r['name']}.json"
            coll["assets"][f"style-{r['name']}"].update(
                {"file:size": sp.stat().st_size, "file:checksum": multihash(md5_file(sp))})
        dump(cdir / "collection.json", coll)
        print(f"{lay.id}: {len(rows)} items", flush=True)
    dump(CATALOG / "catalog.json", root_catalog(layers))
    write_text(CATALOG / "README.md", root_readme(layers))
    write_text(CATALOG / "AGENTS.md", root_agents(layers))
    return layers


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--from-published", action="store_true",
                    help="download the state from the bucket's sync/ folder first")
    args = ap.parse_args()
    build(args.from_published)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
