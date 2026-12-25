# LANDFIRE fuels and vegetation (LF 2025): Portolan mirror

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/catalog.json) · [Source repository](https://github.com/portolan-mirrors/landfire) · [Report a problem](https://github.com/portolan-mirrors/landfire/issues) · [Hosting repository](https://source.coop/portolan-mirrors/landfire)

This repository builds and maintains a [Portolan](https://www.portolan-sdi.org/) catalog
of eight [LANDFIRE](https://landfire.gov/) layers for the conterminous United States,
Alaska and Hawaii, at 30 m:

| Collection | Layer |
|---|---|
| `fbfm40` | 40 Scott and Burgan Fire Behavior Fuel Models |
| `fbfm13` | 13 Anderson Fire Behavior Fuel Models |
| `cbh` | Forest Canopy Base Height |
| `cbd` | Forest Canopy Bulk Density |
| `cc` | Forest Canopy Cover |
| `evt` | Existing Vegetation Type |
| `evc` | Existing Vegetation Cover |
| `evh` | Existing Vegetation Height |

LANDFIRE publishes each layer and region as a zip on its
[Full Extent Downloads](https://landfire.gov/data/FullExtentDownloads) page. This mirror
converts each GeoTIFF to a Cloud Optimized GeoTIFF with the same Int16 codes (checked
with GDAL's band checksum; for CC CONUS, whose GeoTIFF lacks 1,048,576 cells of ocean that
the COG writes as nodata, with a cell count of every value against LANDFIRE's attribute
table), and hosts it on Source Cooperative with LANDFIRE's attribute
CSV, the FGDC metadata, a Parquet table of the classes present, two overview COGs per
layer and the STAC metadata. Each collection has one item per region and a
stac-geoparquet `items.parquet`.

- Catalog: <https://data.source.coop/portolan-mirrors/landfire/catalog.json>
- License: CC0 1.0. Every layer's FGDC metadata states: "These data are marked with a
  Creative Common CC0 1.0 Universal License. These data are in the public domain and do
  not have any use constraints."
- Contact: nissim@radiant.earth
- Tracking issue: [portolan-data#125](https://github.com/portolan-sdi/portolan-data/issues/125)

## Layout

| Path | What |
|---|---|
| `tools/layers.json` | The layers, version and regions |
| `tools/convert.py` | Zip to COG, tables and state (runs on the maintainer's VM) |
| `tools/make_overview.py` | Overview COGs, thumbnails, documented point samples |
| `tools/styles.py` | The renderings: groupings, colours, thumbnail frames |
| `tools/build_catalog.py` | Every STAC object and document under `catalog/` |
| `tools/check_upstream.py` | The weekly change detection |
| `tools/upload_data.py`, `tools/publish.py`, `tools/publish_state.py` | Uploads |
| `catalog/` | The published catalog (tracked metadata; items are generated) |
| `tests/` | The gates (`python3 tests/run_all.py`) |

See [AGENTS.md](AGENTS.md) for how to rebuild and publish.

## How this mirror stays current

LANDFIRE releases one version a year; LF 2025 (version 2.6.0) is the newest on the
download page. `.github/workflows/sync.yml` runs weekly. It reads every page of the
download listing and the HTTP headers (ETag, Last-Modified, size) of the 24 mirrored zips,
and compares them, and the MD5s the page lists, with the state the published catalog was
built from (`sync/state.json` in the bucket). It writes the result to
[`sync/check.json`](https://data.source.coop/portolan-mirrors/landfire/sync/check.json)
with the organization's OIDC role, and downloads nothing.

A GitHub-hosted runner cannot rebuild the mirror: a CONUS zip is up to 9 GB and needs
about three times that on disk to convert. So when a newer version is listed, or a zip
is replaced in place, the job opens the issue "LANDFIRE changed upstream: manual rebuild
needed" with the details, and a maintainer reruns the conversion (AGENTS.md, Rebuilding).
The same weekly run checks that the published metadata equals this repository's main
branch and that every documented query runs; a failure opens "Scheduled sync check
failed", and the next clean run closes it.

Metadata changes publish on merge: `.github/workflows/publish.yml` rebuilds the tree from
the published state and uploads the changed catalog files through the OIDC role.
