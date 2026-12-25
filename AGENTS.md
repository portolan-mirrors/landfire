<!-- ops-sync:begin — synced from portolan-sdi/portolan-ops. Edit there, not here. -->
# Portolan agent norms

All agents MUST read this document before starting work, with no exceptions, ever. (Claude Code does not read `AGENTS.md` but imports this file via a one-line `CLAUDE.md`.) Most of this content is synced downstream from `portolan-ops`. Put repo-specific instructions in `AGENTS.md`, never in `CLAUDE.md`, which the sync overwrites.

## Ground rules

Before you start work, read [norms/repos.md](https://github.com/portolan-sdi/portolan-ops/blob/main/norms/repos.md). Also read each norm the task touches: [norms/ci.md](https://github.com/portolan-sdi/portolan-ops/blob/main/norms/ci.md) for a workflow or CI change, [norms/prose.md](https://github.com/portolan-sdi/portolan-ops/blob/main/norms/prose.md) for prose you publish, and [norms/docs.md](https://github.com/portolan-sdi/portolan-ops/blob/main/norms/docs.md) for docs. The [policies](https://github.com/portolan-sdi/portolan-ops/blob/main/policies/) cover contribution, conduct, AI use, and security. Read the policy a task touches. Report a vulnerability as [SECURITY.md](https://github.com/portolan-sdi/portolan-ops/blob/main/policies/SECURITY.md) says.

The [portolan-spec](https://github.com/portolan-sdi/portolan-spec) repo is the absolute ground truth for the Portolan spec. All other tools are downstream of it.

Before documenting any command, flag, or API, verify that it exists.

Use conventional commits always.

All tickets and PRs MUST follow the [templates](https://github.com/portolan-sdi/portolan-ops/blob/main/templates/).

GitHub applies issue forms only in the web UI. With `gh issue create`, write each form field as a `### <field label>` heading, in the form's order. Include each field the selected form requires. When the form has a Priority field, give one of `P0` to `P3` from the [priority rubric](https://github.com/portolan-sdi/portolan-ops/blob/main/norms/repos.md#priority). Pass the form's type label with `--label`, and pass the body with `--body-file`.

## Org-wide facts

The canonical homepage is <https://www.portolan-sdi.org/>.

Community discussion happens in the [Portolan Google Group](https://groups.google.com/g/portolan) and the [Portolan channel](https://cloudnativegeo.slack.com/archives/C0A1JBH9529) in Cloud-Native Geo Slack. Planning happens in [org-level GitHub projects](https://github.com/orgs/portolan-sdi/projects/1).

Files between `ops-sync` markers are synced from [portolan-ops](https://github.com/portolan-sdi/portolan-ops). They are overwritten on every sync run. To change one, edit it in portolan-ops.

One canonical home per fact. If a value like a color, URL, or policy line exists in portolan-ops, link to it rather than copying it.
<!-- ops-sync:end -->

# LANDFIRE fuels and vegetation: git-backed Portolan mirror

The tools and the tracked metadata of a Portolan catalog of eight LANDFIRE
LF 2025 layers (FBFM40, FBFM13, CBH, CBD, CC, EVT, EVC, EVH) for CONUS,
Alaska and Hawaii, published to Source Cooperative at
`s3://portolan-mirrors/landfire` and served at
<https://data.source.coop/portolan-mirrors/landfire/catalog.json>.
Tracking issue: [portolan-data#125](https://github.com/portolan-sdi/portolan-data/issues/125).
Contact: nissim@radiant.earth.

LANDFIRE distributes zips, not cloud-native files, so this mirror hosts its
own copies: one lossless COG per layer and region, LANDFIRE's attribute CSV
and FGDC XML byte for byte, a Parquet table of the classes present, and two
RGBA overview COGs per layer. About 40 GB in all.

### Edit the generator, not its output

`tools/build_catalog.py` writes every STAC object, `README.md`, `AGENTS.md`
and style under `catalog/`. Nothing there is hand-written. Layer definitions
are in `tools/layers.json`; the renderings (the grouping of codes, colours,
thumbnail frames) in `tools/styles.py`. Item JSON and `items.parquet` are
git-ignored: built and published, never committed. `catalog/*/thumbnail.png`
is committed.

### State

`work/state/state.json` records, per item, the zip (URL, MD5 from LANDFIRE's
page, ETag, Last-Modified, size), the COG (size, MD5, GDAL band checksum,
header, statistics), the CSV, the FGDC facts, the classes Parquet and the
class rows; and the overviews, thumbnails and documented point samples. It
is published at `sync/state.json`. `tools/build_catalog.py --from-published`
rebuilds the tree from it, so CI needs no data. Never hand-edit the state.

### Publishing

Metadata: `.github/workflows/publish.yml` publishes every push to main (while
it is the tip) with the org's OIDC role; it uploads the catalog only. Data
(COGs, tables, XML, overviews) and the state are uploaded from the VM:

```bash
.venv/bin/python tools/upload_data.py --via-proxy --confirm \
  && .venv/bin/python tools/publish.py --via-proxy --confirm \
  && .venv/bin/python tools/publish_state.py --via-proxy --confirm
```

`--via-proxy` writes through the data.source.coop gateway with the AWS
profile `source-coop-proxy` (`credential_process = source-coop creds`,
`endpoint_url = https://data.source.coop`), so credentials refresh during a
long upload. Do not export `source-coop creds` into the shell: exported keys
override the profile.

Order matters: data, then catalog, then state. `tools/publish.py` runs
`tools/preflight.py` first and never deletes. This repository does not use
`portolan push`. `tools/upload_data.py` compares a multipart object by size
alone: pass `--force` after replacing a COG with one of the same size.

### Rebuilding (a new LANDFIRE version or a replaced zip)

`.github/workflows/sync.yml` checks LANDFIRE weekly and opens the issue
"LANDFIRE changed upstream: manual rebuild needed". A runner cannot hold a
CONUS GeoTIFF, so rebuild on a machine with GDAL and about 100 GB of scratch:

1. For a new version, set `version`, `version_label` and `version_number` in
   `tools/layers.json`. The time interval (the FGDC calendar date), the DOI,
   the citation and the cite-as titles come from the converted FGDC metadata
   and `tools/layers.json`; `build_catalog.state_problems` refuses an item
   from another version or without a DOI.
2. `python tools/convert.py --jobs 6` (download, MD5 check, COG, band checksum
   check; about an hour for CONUS on 64 cores).
3. `python tools/make_overview.py` (overviews, thumbnails, point samples).
4. `python tools/build_catalog.py`, then `python tests/run_all.py`. Run
   `tests/test_doc_queries.py` after publishing: it reads the published files.
5. Measure the upload (`tools/upload_data.py` dry run prints the GB), then
   publish as above, commit the tracked files, and let CI verify.

### Validation

`python3 tests/run_all.py` after a build (rashid, stac-node-validator, links,
the generated tree, the change detection, the publish contract).
`tests/test_doc_queries.py` runs every documented query against the
published files and compares the point recipe's output with the docs.

### Upstream facts that are easy to get wrong

- Two nodata conventions. CONUS and Hawaii GeoTIFFs declare nodata 32767,
  but outside cells hold -9999 ("Fill-NoData" in the attribute table); their
  COGs declare -9999. Alaska GeoTIFFs declare -32768, which their outside
  cells hold, and the attribute table leaves those cells out; their COGs keep
  -32768. `convert.nodata_for` refuses anything else.
- The CONUS and Hawaii GeoTIFFs carry statistics with the fill cells counted;
  `tools/convert.py` replaces them with exact statistics from the value
  attribute table.
- The rasters are Int16, so no GeoTIFF palette: colours come from the CSV.
- Each region has its own Albers CRS; Hawaii's has no EPSG code.
- The EVT CSV is the national list; the CBD and CBH CSVs start with a UTF-8
  byte order mark.
- The FGDC definition of `CC_PERCENT` ("Canopy height meters * 10
  (midpoints)") is wrong; the column is the cover class.
- landfire.gov answers Python's default user agent with 403.
