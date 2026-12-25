#!/usr/bin/env python3
"""The generated tree is complete: every collection with items has its
stac-geoparquet index, one row per item, and every file in the state is an
asset with the state's size and MD5.

Run after tools/build_catalog.py (CI builds the tree from the published state
first). Fails when a collection that has items has no items.parquet, when the
parquet lacks a stac-geoparquet column, or when the state, the item files, the
item links and the parquet rows disagree. A collection whose data sits at
collection level, with no items (PORTO-CORE-017, rashid PTL-COL-001), needs no
index; this catalog has none, but the test allows it. Also checks that
state_problems() refuses an item from another version or without a DOI.
"""
import json
import sys
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import copy  # noqa: E402

from build_catalog import CATALOG, PUBLIC, STATE_FILE, state_problems  # noqa: E402
import styles  # noqa: E402

REQUIRED = {"id", "stac_version", "assets", "bbox", "geometry", "collection", "links"}
failures = []
state = json.loads(STATE_FILE.read_text())
root = json.loads((CATALOG / "catalog.json").read_text())
children = [link["href"] for link in root["links"] if link["rel"] == "child"]
layers = json.loads((ROOT / "tools" / "layers.json").read_text())
if len(children) != len(layers["layers"]):
    failures.append(f"the root has {len(children)} collections, expected {len(layers['layers'])}")
for href in children:
    cpath = (CATALOG / href).resolve()
    cdir = cpath.parent
    coll = json.loads(cpath.read_text())
    cid = coll["id"]
    item_files = sorted(p for p in cdir.glob("*/*.json") if p.stem == p.parent.name)
    linked = [(cdir / link["href"]).resolve() for link in coll["links"] if link["rel"] == "item"]
    if not item_files:
        if (cdir / "items.parquet").exists():
            failures.append(f"{cid}: items.parquet without items")
        print(f"ok  {cid}: collection-level data, no items, no index needed")
        continue
    parquet = cdir / "items.parquet"
    if not parquet.exists():
        failures.append(f"{cid}: items.parquet is missing")
        continue
    if coll["assets"].get("items", {}).get("roles") != ["collection-mirror"]:
        failures.append(f"{cid}: no collection-mirror asset for items.parquet")
    table = pq.read_table(parquet)
    geo = json.loads(pq.ParquetFile(parquet).metadata.metadata[b"geo"])
    types = geo["columns"]["geometry"]["geometry_types"]
    if types != ["MultiPolygon"]:
        # rustac lists mixed geometry types in an unordered set, so the file
        # would differ from run to run and CI's drift check would fail.
        failures.append(f"{cid}: items.parquet geometry types {types}, expected MultiPolygon")
    missing = REQUIRED - set(table.column_names)
    if missing:
        failures.append(f"{cid}: items.parquet lacks {sorted(missing)}")
    ids = table.column("id").to_pylist()
    if sorted(ids) != sorted(p.stem for p in item_files) or len(set(ids)) != len(ids):
        failures.append(f"{cid}: parquet rows and item files differ")
    if sorted(linked) != sorted(p.resolve() for p in item_files):
        failures.append(f"{cid}: the item links do not resolve to exactly the item files")
    expected = {}
    for rec in state["items"].values():
        if rec["layer"] != cid:
            continue
        for part in ("cog", "csv", "xml", "classes_parquet"):
            expected[f"{PUBLIC}/{rec[part]['path']}"] = (rec[part]["size"],
                                                         "d50110" + rec[part]["md5"])
        expected[rec["zip"]["url"]] = (rec["zip"]["size"], "d50110" + rec["zip"]["md5"])
    found = {}
    for p in item_files:
        item = json.loads(p.read_text())
        if item["id"] != p.stem or item.get("collection") != cid:
            failures.append(f"{cid}: {p.name} holds the item {item['id']}")
        for a in item["assets"].values():
            found[a["href"]] = (a.get("file:size"), a.get("file:checksum"))
        classes = item["assets"]["data"].get("classification:classes") or []
        rec = state["items"][f"{cid}/{item['properties']['landfire:region'].lower()}"]
        if sorted(c["value"] for c in classes) != sorted(r["VALUE"] for r in rec["classes"]):
            failures.append(f"{cid}: {item['id']} classes differ from the raster's")
        # The renders: one per rendering, in the styles' order, each with the
        # data asset's nodata. The landfire render colours every class the
        # raster holds; a grouped one leaves ungrouped codes transparent, as
        # its overview does.
        renders = item["properties"].get("renders") or {}
        want = [r["name"] for r in styles.renderings(cid)]
        if list(renders) != want:
            failures.append(f"{cid}: {item['id']} renders {list(renders)}, expected {want}")
        for name, r in renders.items():
            if r.get("nodata") != item["assets"]["data"]["nodata"]:
                failures.append(f"{cid}: {item['id']} render {name} nodata differs from the data's")
            missing = [c["value"] for c in classes if str(c["value"]) not in r.get("colormap", {})]
            if missing and name == "landfire":
                failures.append(f"{cid}: {item['id']} render {name} lacks codes {missing[:5]}")
    if found != expected:
        failures.append(f"{cid}: assets differ from the state: "
                        f"{sorted(set(found) ^ set(expected))[:3]}")
    for links in table.column("links").to_pylist():
        if any("://" not in link["href"] for link in links):
            failures.append(f"{cid}: items.parquet holds a relative link")
            break
    print(f"ok  {cid}: {len(ids)} items, {len(expected)} files")

# The state gate: the current state passes, and a stale or DOI-less item fails.
if state_problems(state):
    failures.append(f"the state has problems: {state_problems(state)[:3]}")
stale = copy.deepcopy(state)
stale["items"]["cc/conus"]["version"] = "LF2024"
if not any("cc/conus: converted from LF2024" in p for p in state_problems(stale)):
    failures.append("state_problems accepts an item from another version")
no_doi = copy.deepcopy(state)
no_doi["items"]["cc/hi"]["xml"]["fgdc"]["doi"] = None
if not any("cc/hi: the FGDC metadata gives no DOI" in p for p in state_problems(no_doi)):
    failures.append("state_problems accepts an item without a DOI")

if failures:
    print("\n".join(f"FAIL {f}" for f in failures))
    sys.exit(1)
print("generated tree complete")
