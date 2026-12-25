"""Refuse to publish a catalog tree that is not complete and self-consistent.

tools/publish.py calls ``problems()`` before any upload, dry run included:

* the root is the LANDFIRE catalog and every collection directory is one of
  its children;
* every child collection has its generated ``items.parquet`` and declares it,
  and every local file a collection declares (index, styles, thumbnail)
  matches its declared size and MD5;
* every item JSON under a collection is linked from it;
* when the data directory is on this machine, every hosted data file an item
  or collection declares (COG, tables, FGDC XML, overviews) is there with the
  declared size, and files under 100 MB also match the declared MD5.

In CI the data directory is absent and the data check is skipped: the
published files are the ones the state describes.

    python tools/preflight.py      # prints the problems, exits 1 if any
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

MULTIHASH = "d50110"
PUBLIC = "https://data.source.coop/portolan-mirrors/landfire/"
SMALL = 100 * 1024 * 1024


def md5_multihash(path: Path) -> str:
    digest = hashlib.md5()  # noqa: S324 - a checksum
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return MULTIHASH + digest.hexdigest()


def data_dir() -> Path | None:
    from publish import load_config
    configured = load_config().get("data_dir")
    if not configured:
        return None
    path = (ROOT / configured).resolve()
    return path if path.is_dir() else None


def check_asset(owner: str, key: str, asset: dict, folder: Path, data: Path | None,
                out: list[str]) -> None:
    href = asset.get("href")
    if not isinstance(href, str) or not href.strip():
        out.append(f"{owner}: the {key} asset has no usable href")
        return
    if href.startswith(PUBLIC):
        if data is None:
            return
        local = data / href[len(PUBLIC):]
        if not local.is_file():
            out.append(f"{owner}: {href} is not in the data directory ({local})")
            return
    elif "://" in href:
        return
    else:
        local = (folder / href).resolve()
        if not local.is_file():
            out.append(f"{owner}: the {key} asset points at {href}, which is missing")
            return
    size = local.stat().st_size
    if asset.get("file:size") not in (None, size):
        out.append(f"{owner}: {local.name} is {size} bytes, the metadata declares "
                   f"{asset['file:size']}")
    elif asset.get("file:checksum") and size <= SMALL and \
            asset["file:checksum"] != md5_multihash(local):
        out.append(f"{owner}: {local.name} does not match its declared file:checksum")


def problems(base: Path, state_dir: Path | None = None) -> list[str]:
    out: list[str] = []
    root_path = base / "catalog.json"
    if not root_path.exists():
        return [f"{root_path} is missing; run tools/build_catalog.py"]
    root = json.loads(root_path.read_text())
    if root.get("id") != "landfire":
        out.append(f"the root catalog is {root.get('id')!r}, not 'landfire'")
    children = [link["href"] for link in root.get("links", []) if link.get("rel") == "child"]
    if not children:
        out.append("the root catalog has no child collection; build the tree first")
    linked = {(base / href).resolve().parent for href in children}
    for d in sorted(p for p in base.iterdir() if p.is_dir() and not p.name.startswith(".")
                    and p.name != "_assets"):
        if d.resolve() not in linked:
            out.append(f"{d.name}/ is not a child of the root; rebuild the tree")
    if state_dir is not None and (state_dir / "state.json").exists():
        from build_catalog import state_problems
        out += [f"state: {p}" for p in
                state_problems(json.loads((state_dir / "state.json").read_text()))[:5]]
    data = data_dir()
    for href in children:
        cpath = (base / href).resolve()
        if not cpath.exists():
            out.append(f"child {href} is missing")
            continue
        cdir = cpath.parent
        coll = json.loads(cpath.read_text())
        cid = coll.get("id")
        assets = coll.get("assets") or {}
        if not (cdir / "items.parquet").exists():
            out.append(f"{cid}: items.parquet is missing; build the tree first")
        if (assets.get("items") or {}).get("href") != "./items.parquet":
            out.append(f"{cid}: no items asset for ./items.parquet")
        for key, asset in assets.items():
            check_asset(cid, key, asset, cdir, data, out)
        item_hrefs = {(cdir / link["href"]).resolve() for link in coll.get("links", [])
                      if link.get("rel") == "item"}
        for item_path in sorted(cdir.glob("*/*.json")):
            if item_path.parent.name == "styles":
                continue
            if item_path.resolve() not in item_hrefs:
                out.append(f"{cid}: {item_path.relative_to(base)} is not linked from the collection")
                continue
            item = json.loads(item_path.read_text())
            for key, asset in (item.get("assets") or {}).items():
                check_asset(item.get("id"), key, asset, item_path.parent, data, out)
        if len(item_hrefs) != len([p for p in item_hrefs if p.exists()]):
            out.append(f"{cid}: an item link points at a missing file; build the tree first")
    return out


def main() -> int:
    found = problems(ROOT / "catalog", ROOT / "work" / "state")
    for p in found:
        print(f"FAIL {p}")
    if not found:
        print("preflight ok")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
