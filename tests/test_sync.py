#!/usr/bin/env python3
"""The change detection reads LANDFIRE's listing and zip headers right.

Offline: a listing page fixture in LANDFIRE's markup, and hand-made states
and headers. Checks that a page parses into URLs with MD5s, that a newer
version, a replaced zip and a vanished zip are each reported, and that an
unchanged upstream reports nothing.
"""
import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check_upstream  # noqa: E402
import upstream  # noqa: E402

PAGE = """
<div><a href="/data-downloads/HI_LF2025/LF2025_FBFM40_HI.zip">Download</a>
<span>Hawaii LF 2025</span> File Size: (6.67 MB) | Checksum: {4126FF6D3092064D9661B1C0EDD5D3ED}</div>
<div><a href="/data-downloads/HI_LF2024/LF2024_FBFM40_HI.zip">Download</a>
File Size: (6.68 MB) | Checksum: {0965d5a419501afa906efcf9fc657b00}</div>
<div><a href="/data-downloads/HI_Disturbance/LF2025_LDist25_HI.zip">Download</a>
File Size: (647 KB) | Checksum: {29702cc5215d0b371bd967fc9c1f3afd}</div>
"""
URL = "https://landfire.gov/data-downloads/HI_LF2025/LF2025_FBFM40_HI.zip"
HEAD = {"etag": '"68496a-66091f3c977be"', "last_modified": "Wed, 18 Nov 2026 19:23:56 GMT",
        "size": 6834538}
STATE = {"items": {"fbfm40/hi": {
    "code": "FBFM40", "region": "HI", "version": "LF2025",
    "zip": dict(HEAD, url=URL, md5="4126ff6d3092064d9661b1c0edd5d3ed")}}}

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


zips = upstream.parse_page(PAGE)
check(len(zips) == 3, f"parsed {len(zips)} zips, expected 3")
check(zips.get(URL, {}).get("md5") == "4126ff6d3092064d9661b1c0edd5d3ed",
      "the MD5 is not read, or not lower-cased")
check(zips.get(URL, {}).get("size_label") == "6.67 MB", "the size label is not read")
layers = upstream.load_layers()
found = upstream.layer_zips(zips, layers)
check(set(found) == {("FBFM40", "HI")}, f"layer zips: {set(found)}")
check(set(found[("FBFM40", "HI")]) == {"LF2024", "LF2025"}, "versions not grouped")

report = check_upstream.compare(STATE, found, {URL: HEAD})
check(not any(report.values()), f"an unchanged upstream reports {report}")

newer = copy.deepcopy(found)
newer[("FBFM40", "HI")]["LF2026"] = {"url": URL.replace("2025", "2026"), "md5": "0" * 32}
report = check_upstream.compare(STATE, newer, {URL: HEAD})
check([r["listed"] for r in report["newer"]] == ["LF2026"], f"newer not reported: {report}")

report = check_upstream.compare(STATE, found, {URL: dict(HEAD, etag='"other"')})
check(len(report["changed"]) == 1 and "etag" in report["changed"][0]["diffs"],
      f"a replaced zip is not reported: {report}")

moved = copy.deepcopy(found)
moved[("FBFM40", "HI")]["LF2025"]["md5"] = "f" * 32
report = check_upstream.compare(STATE, moved, {URL: HEAD})
check(len(report["changed"]) == 1 and "md5" in report["changed"][0]["diffs"],
      f"a new page MD5 is not reported: {report}")

gone = {("FBFM40", "HI"): {"LF2024": found[("FBFM40", "HI")]["LF2024"]}}
report = check_upstream.compare(STATE, gone, {URL: HEAD})
check(len(report["missing"]) == 1, f"a vanished zip is not reported: {report}")

report = check_upstream.compare(STATE, found, {})
check(len(report["missing"]) == 1, f"a failed HEAD is not reported: {report}")

check("Newer versions" in check_upstream.markdown(
    check_upstream.compare(STATE, newer, {URL: HEAD})), "the issue body omits newer versions")

if failures:
    print("\n".join(f"FAIL {f}" for f in failures))
    sys.exit(1)
print("change detection ok")
