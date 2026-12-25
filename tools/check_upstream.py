"""Detect a new LANDFIRE release, or a changed zip, against the build state.

The change signal is cheap: every page of LANDFIRE's Full Extent Downloads
(about a dozen requests) and one HEAD per mirrored zip (24). It compares them
with the state the published catalog was built from (``sync/state.json`` in
the bucket, or ``work/state/state.json`` with ``--local``):

* ``newer``: a version later than the mirrored one is listed for a layer and
  region (for example LF2026_FBFM40_CONUS.zip);
* ``changed``: a mirrored zip's MD5 on the page, or its ETag, Last-Modified or
  Content-Length, differs from the state (LANDFIRE has replaced it in place);
* ``missing``: a mirrored zip is no longer listed, or its HEAD fails.

It never downloads a zip. A change needs a rebuild on a machine that can hold
a CONUS GeoTIFF (tools/convert.py), so this script only reports: it writes
``work/sync/report.json`` and ``work/sync/report.md`` (the issue body), and,
in GitHub Actions, the ``changed`` output.

    python tools/check_upstream.py            # against the published state
    python tools/check_upstream.py --local    # against work/state/state.json
    python tools/check_upstream.py --publish  # also write sync/check.json to the bucket

``--publish`` records the result, with the time of the check, at
``sync/check.json`` beside the catalog (CI writes it with the org's OIDC
role), so a reader can see when the mirror was last compared with LANDFIRE.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import upstream  # noqa: E402

PUBLIC = "https://data.source.coop/portolan-mirrors/landfire"
LOCAL_STATE = ROOT / "work" / "state" / "state.json"
OUT = ROOT / "work" / "sync"


def load_state(local: bool) -> dict:
    if local:
        return json.loads(LOCAL_STATE.read_text())
    with urllib.request.urlopen(f"{PUBLIC}/sync/state.json", timeout=120) as resp:
        return json.loads(resp.read())


def compare(state: dict, found: dict, heads: dict) -> dict:
    report = {"newer": [], "changed": [], "missing": []}
    for key, rec in sorted(state["items"].items()):
        code, region, version = rec["code"], rec["region"], rec["version"]
        listed = found.get((code, region), {})
        later = sorted(v for v in listed if v > version)
        if later:
            report["newer"].append({"item": key, "mirrored": version, "listed": later[-1],
                                    "url": listed[later[-1]]["url"]})
        cur = listed.get(version)
        if cur is None:
            report["missing"].append({"item": key, "url": rec["zip"]["url"],
                                      "why": "no longer on the download page"})
            continue
        head = heads.get(rec["zip"]["url"])
        if head is None:
            report["missing"].append({"item": key, "url": rec["zip"]["url"],
                                      "why": "HEAD failed"})
            continue
        diffs = {}
        if cur.get("md5") != rec["zip"]["md5"]:
            diffs["md5"] = [rec["zip"]["md5"], cur.get("md5")]
        for field, was in (("etag", rec["zip"]["etag"]),
                           ("last_modified", rec["zip"]["last_modified"]),
                           ("size", rec["zip"]["size"])):
            if head.get(field) != was:
                diffs[field] = [was, head.get(field)]
        if diffs:
            report["changed"].append({"item": key, "url": rec["zip"]["url"], "diffs": diffs})
    return report


def markdown(report: dict) -> str:
    lines = ["The weekly check of LANDFIRE's [Full Extent Downloads]"
             f"({upstream.LISTING}) found a change. GitHub Actions cannot rebuild the "
             "mirror: a CONUS zip is up to 9 GB and its GeoTIFF needs more disk than a runner "
             "has. Rebuild on the maintainer's machine as the repository AGENTS.md says "
             "(Rebuilding).", ""]
    if report["newer"]:
        lines += ["### Newer versions listed", ""]
        lines += [f"- `{r['item']}`: mirrored {r['mirrored']}, listed {r['listed']} "
                  f"({r['url']})" for r in report["newer"]]
        lines.append("")
    if report["changed"]:
        lines += ["### Zips replaced in place", ""]
        for r in report["changed"]:
            d = "; ".join(f"{k} {v[0]} -> {v[1]}" for k, v in r["diffs"].items())
            lines.append(f"- `{r['item']}` ({r['url']}): {d}")
        lines.append("")
    if report["missing"]:
        lines += ["### Mirrored zips no longer available", ""]
        lines += [f"- `{r['item']}` ({r['url']}): {r['why']}" for r in report["missing"]]
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--local", action="store_true", help="compare with work/state/state.json")
    ap.add_argument("--publish", action="store_true",
                    help="upload the result to sync/check.json (needs AWS credentials)")
    ap.add_argument("--via-proxy", action="store_true",
                    help="with --publish, write through data.source.coop")
    args = ap.parse_args()
    state = load_state(args.local)
    layers = upstream.load_layers()
    found = upstream.layer_zips(upstream.listing(), layers)
    heads = {}
    for rec in state["items"].values():
        try:
            heads[rec["zip"]["url"]] = upstream.head(rec["zip"]["url"])
        except RuntimeError as exc:
            print(f"warning: {exc}")
    report = compare(state, found, heads)
    changed = any(report[k] for k in ("newer", "changed", "missing"))
    report["checked"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    report["mirrored"] = sorted({rec["version"] for rec in state["items"].values()})
    report["zips_checked"] = len(heads)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(report, indent=1) + "\n")
    (OUT / "report.md").write_text(markdown(report) if changed else "No change.\n")
    print(f"newer {len(report['newer'])}, changed {len(report['changed'])}, "
          f"missing {len(report['missing'])} of {len(state['items'])} items")
    if args.publish:
        import publish
        config = publish.load_config()
        if args.via_proxy:
            config = publish.via_proxy(config)
        bucket, prefix = publish.split_s3_uri(config["write_prefix"])
        client = publish.s3_client(publish.aws_session(config), config)
        client.upload_file(str(OUT / "report.json"), bucket, f"{prefix}/sync/check.json",
                           ExtraArgs={"ContentType": "application/json"})
        print(f"wrote s3://{bucket}/{prefix}/sync/check.json")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
            fh.write(f"changed={'true' if changed else 'false'}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
