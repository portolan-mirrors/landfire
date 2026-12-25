"""Read what LANDFIRE publishes: the Full Extent Downloads listing and the zips.

LANDFIRE has no STAC or bucket listing. Its download page,
https://landfire.gov/data/FullExtentDownloads, is a paged list of zips, each
with a size label and an MD5 checksum. This module reads every page of it,
finds the zips of the layers in ``tools/layers.json``, and reads one zip's
HTTP headers (ETag, Last-Modified, Content-Length) with a HEAD request.

    python tools/upstream.py            # print the newest version per layer and region
"""
from __future__ import annotations

import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAYERS_FILE = ROOT / "tools" / "layers.json"
SITE = "https://landfire.gov"
LISTING = f"{SITE}/data/FullExtentDownloads"
# landfire.gov answers the default Python user agent with 403.
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; portolan-mirror-sync)"}
ZIP_RE = re.compile(r'href="(/data-downloads/[^"]+\.zip)"')
CHECKSUM_RE = re.compile(r"Checksum:\s*\{([0-9a-fA-F]{32})\}")
SIZE_RE = re.compile(r"File Size:\s*\(([^)]+)\)")
NAME_RE = re.compile(r"/LF(\d{4})_([A-Za-z0-9]+)_([A-Z]+)\.zip$")
MAX_PAGES = 60


def load_layers() -> dict:
    return json.loads(LAYERS_FILE.read_text())


def fetch(url: str, method: str = "GET", attempts: int = 4) -> tuple[bytes, dict]:
    last = None
    for attempt in range(attempts):
        try:
            req = urllib.request.Request(url, headers=HEADERS, method=method)
            with urllib.request.urlopen(req, timeout=120) as resp:
                body = resp.read() if method == "GET" else b""
                return body, {k.lower(): v for k, v in resp.headers.items()}
        except (urllib.error.URLError, TimeoutError) as exc:
            last = exc
            time.sleep(2 ** attempt)
    raise RuntimeError(f"{method} {url} failed: {last}")


def parse_page(text: str) -> dict[str, dict]:
    """Each zip on one listing page, with its size label and MD5.

    A zip's checksum is the first one after its link, before the next link.
    """
    out = {}
    links = list(ZIP_RE.finditer(text))
    for i, m in enumerate(links):
        end = links[i + 1].start() if i + 1 < len(links) else len(text)
        block = html.unescape(re.sub(r"<[^>]+>", " ", text[m.end():end]))
        md5 = CHECKSUM_RE.search(block)
        size = SIZE_RE.search(block)
        out[SITE + m.group(1)] = {
            "md5": md5.group(1).lower() if md5 else None,
            "size_label": size.group(1).strip() if size else None,
        }
    return out


def listing() -> dict[str, dict]:
    """Every zip the download page lists, over all its pages."""
    out: dict[str, dict] = {}
    for page in range(MAX_PAGES):
        body, _ = fetch(f"{LISTING}?page={page}")
        found = parse_page(body.decode("utf-8", "replace"))
        new = {k: v for k, v in found.items() if k not in out}
        if not new:
            break
        out.update(new)
    else:
        raise RuntimeError(f"{LISTING} has more than {MAX_PAGES} pages; raise MAX_PAGES")
    if not out:
        raise RuntimeError(f"{LISTING} listed no zips; the page layout may have changed")
    return out


def layer_zips(zips: dict[str, dict], layers: dict) -> dict[tuple[str, str], dict[str, dict]]:
    """{(code, region): {version: {url, md5, size_label}}} for the layers we mirror."""
    codes = {lay["code"] for lay in layers["layers"]}
    regions = set(layers["regions"])
    out: dict[tuple[str, str], dict[str, dict]] = {}
    for url, rec in zips.items():
        m = NAME_RE.search(url)
        if not m:
            continue
        year, code, region = m.groups()
        if code in codes and region in regions:
            out.setdefault((code, region), {})[f"LF{year}"] = dict(rec, url=url)
    return out


def head(url: str) -> dict:
    """ETag, Last-Modified and Content-Length of one zip."""
    _, h = fetch(url, method="HEAD")
    return {"etag": h.get("etag"), "last_modified": h.get("last-modified"),
            "size": int(h["content-length"]) if h.get("content-length") else None}


def zip_url(version: str, code: str, region: str) -> str:
    return f"{SITE}/data-downloads/{region}_{version}/{version}_{code}_{region}.zip"


def main() -> int:
    layers = load_layers()
    found = layer_zips(listing(), layers)
    for (code, region), versions in sorted(found.items()):
        newest = max(versions)
        print(f"{code:7} {region:5} newest {newest}  ({', '.join(sorted(versions))})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
