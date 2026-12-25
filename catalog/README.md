# LANDFIRE fuels and vegetation

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/catalog.json) · [Source repository](https://github.com/portolan-mirrors/landfire) · [Report a problem](https://github.com/portolan-mirrors/landfire/issues) · [Hosting repository](https://source.coop/portolan-mirrors/landfire)

[LANDFIRE](https://landfire.gov/) maps the vegetation and wildland fuels of the United States at 30 m:
which fuel model carries a surface fire at a place, how high the canopy starts and how dense
it is, and what vegetation grows there. LANDFIRE is a program of the U.S. Department of the
Interior and the USDA Forest Service, produced at the USGS EROS Center. Its FGDC metadata
states the purpose: "LF 2025 products are designed to facilitate national and regional level strategic fire and resource management planning and reporting of management activities." and "The principal purposes of the products include providing: 1) national level landscape scale geospatial products to support fire and fuels management planning and 2) consistent fuels products to support fire planning, analysis, and budgeting to evaluate fire management alternatives."

This catalog mirrors eight LF 2025 (version 2.6.0) layers for the
conterminous United States (CONUS), Alaska and Hawaii from LANDFIRE's
[Full Extent Downloads](https://landfire.gov/data/FullExtentDownloads). LANDFIRE distributes each layer and region as a zip;
this mirror converts each GeoTIFF to a Cloud Optimized GeoTIFF with the same codes, so a
reader can sample a point or a window over HTTP without the multi-gigabyte download, and
keeps LANDFIRE's attribute CSV, a Parquet table of the classes present and the FGDC metadata
beside it. See the [agent guide](AGENTS.md) for recipes.

| Collection | Theme | Docs |
|---|---|---|
| [LANDFIRE LF 2025 40 Scott and Burgan Fire Behavior Fuel Models (FBFM40)](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/fbfm40/collection.json) | Fuel | [README](fbfm40/README.md), [agent guide](fbfm40/AGENTS.md) |
| [LANDFIRE LF 2025 13 Anderson Fire Behavior Fuel Models (FBFM13)](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/fbfm13/collection.json) | Fuel | [README](fbfm13/README.md), [agent guide](fbfm13/AGENTS.md) |
| [LANDFIRE LF 2025 Forest Canopy Base Height (CBH)](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/cbh/collection.json) | Fuel | [README](cbh/README.md), [agent guide](cbh/AGENTS.md) |
| [LANDFIRE LF 2025 Forest Canopy Bulk Density (CBD)](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/cbd/collection.json) | Fuel | [README](cbd/README.md), [agent guide](cbd/AGENTS.md) |
| [LANDFIRE LF 2025 Forest Canopy Cover (CC)](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/cc/collection.json) | Fuel | [README](cc/README.md), [agent guide](cc/AGENTS.md) |
| [LANDFIRE LF 2025 Existing Vegetation Type (EVT)](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/evt/collection.json) | Vegetation | [README](evt/README.md), [agent guide](evt/AGENTS.md) |
| [LANDFIRE LF 2025 Existing Vegetation Cover (EVC)](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/evc/collection.json) | Vegetation | [README](evc/README.md), [agent guide](evc/AGENTS.md) |
| [LANDFIRE LF 2025 Existing Vegetation Height (EVH)](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/evh/collection.json) | Vegetation | [README](evh/README.md), [agent guide](evh/AGENTS.md) |

## Use and limits

LANDFIRE's metadata: "Products are created at a 30meter raster; however, the applicability of products varies by location and specific use." It names national and regional strategic
planning and planning for large sub-regional landscapes as the intended uses, and asks managers
to evaluate the products against the scale of their own needs. The fuel layers reflect
disturbances to the end of fiscal year 2025 (September 30, 2025).

## License

CC0 1.0. The FGDC metadata of every layer states: "These data are marked with a Creative Common CC0 1.0 Universal License. These data are in the public domain and do not have any use constraints."

## How this mirror stays current

The FGDC metadata gives LANDFIRE's update frequency as "Annually". A weekly GitHub Actions job reads the download
page and the headers of each mirrored zip, and opens an issue in the
[source repository](https://github.com/portolan-mirrors/landfire) when a newer version or a changed zip appears; a maintainer then
reruns the conversion. See the repository README.
