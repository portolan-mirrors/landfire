# LANDFIRE LF 2025 40 Scott and Burgan Fire Behavior Fuel Models (FBFM40)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/fbfm40/collection.json) · [Source repository](https://github.com/portolan-mirrors/landfire) · [Report a problem](https://github.com/portolan-mirrors/landfire/issues) · [Hosting repository](https://source.coop/portolan-mirrors/landfire)

LANDFIRE's 2025 Update (LF 2025) 40 Scott and Burgan Fire Behavior Fuel Models (FBFM40) product represents distinct distributions of fuel loadings found among surface fuel components (live and dead), size classes, and fuel types (Scott and Burgan 2005). The fuel models are described by the most common fire carrying fuel type (grass, grass/shrub, brush, timber, or slash), loading and surface area-to-volume ratio by size class and component, fuel bed depth, and moisture of extinction. FBFM40 contains more fuel models for every fuel type than 13 Anderson Fire Behavior Fuel Models (FBFM13) and the number of fuel models representing relatively high dead fuel moisture content is increased. In FBFM40 fuel models with an herbaceous component are dynamic, to simulate curing, rather than remaining constant. To create the FBFM40 product, expert rulesets were developed to understand how different types of disturbance would change pre-disturbance fuel models to post disturbance fuels, based on the severity and time since disturbance. These rulesets are represented in the LF Total Fuel Change (LFTFC) Tool and Database for both disturbed and non-disturbed areas. In LF 2025, non-disturbed fuels have the same vegetation assignment as the LF 2016 Remap vegetation assignment. To designate disturbed areas where FBFM40 is modified, the aggregated Annual Disturbance products from 2016 to 2025 in the LF Fuel Disturbance (FDist) product are used. All existing disturbances between 2016-2025 are represented in LF 2025, and the products are intended to be used in 2026 (the year of release). When using any product from the LF 2025 fuel product suite, users should consider adjusting fuel layers for disturbances that occurred after the end of the 2025 fiscal year (after September 30, 2025). Disturbances that occurred after the end of the 2025 fiscal year are not accounted for within LF 2025 fuel products.

LANDFIRE is a program of the U.S. Department of the Interior and the USDA Forest Service;
the USGS EROS Center produces the data. This collection mirrors LANDFIRE's
[FBFM40 product](https://landfire.gov/fuel/fbfm40) from the [Full Extent Downloads](https://landfire.gov/data/FullExtentDownloads) page:
LF 2025 (version 2.6.0), published 2026-04-30
according to the FGDC metadata, which states the update frequency as "Annually". The class definitions follow [Scott and Burgan (2005), Standard fire behavior fuel models, RMRS-GTR-153](https://doi.org/10.2737/RMRS-GTR-153).
See the [agent guide](AGENTS.md) for join keys, projections and recipes.

## Items

One item per region, each from one LANDFIRE zip, converted to a Cloud Optimized GeoTIFF
of the same 30 m Int16 codes. The counts below are generated from LANDFIRE's value
attribute tables by `tools/build_catalog.py`.

| Item | Region | COG size | Grid (rows x columns) | Nodata | Classes present | Mapped cells |
|---|---|---|---|---|---|---|
| [`fbfm40-conus`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/fbfm40/fbfm40-conus/fbfm40-conus.json) | Conterminous United States | 3.65 GB | 101,538 x 156,335 | -9999 | 44 | 9,795,530,328 |
| [`fbfm40-ak`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/fbfm40/fbfm40-ak/fbfm40-ak.json) | Alaska | 0.73 GB | 65,974 x 125,270 | -32768 | 37 | 2,118,408,226 |
| [`fbfm40-hi`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/fbfm40/fbfm40-hi/fbfm40-hi.json) | Hawaii | 8.8 MB | 12,600 x 20,385 | -9999 | 35 | 28,373,991 |

## Schema

Band 1 holds the FBFM40 code (Int16). The cells outside the mapped area hold the nodata
value, which differs by region: see the table above and each item's `nodata`. Each item's data asset lists every code present in that region in
`classification:classes`, with LANDFIRE's class name and display colour, and each item
carries three tables:

- `classes`: Parquet, one row per code present, with `PIXELS` (the cell count) and every
  column of LANDFIRE's CSV;
- `attributes`: LANDFIRE's attribute CSV as published, every code LANDFIRE defines;
- `metadata`: the FGDC XML from the zip.

The most common classes across the three regions (generated):

| Code | Class | Share of mapped cells (all regions) |
|---|---|---|
| 102 | GR2: Low load, dry climate grass. | 16.1% |
| 93 | NB3: Agriculture. | 11.6% |
| 122 | GS2: Moderate load, dry climate grass-shrub. | 9.6% |
| 98 | NB8: Water. | 7.7% |
| 186 | TL6: Moderate load, broadleaf litter. | 4.6% |
| 91 | NB1: Urban/developed. | 3.9% |
| 101 | GR1: Short, sparse, dry climate grass. | 3.8% |
| 161 | TU1: Light load, dry climate timber-grass-shrub. | 3.7% |
| 182 | TL2: Low load, broadleaf litter. | 3.4% |
| 142 | SH2: Moderate load, dry climate shrub. | 3.3% |

## Quickstart

The FBFM40 code and its attribute row at one point:

```python
import duckdb
import rasterio
from rasterio.warp import transform

lon, lat = -118.75, 34.08  # the Santa Monica Mountains, California
con = duckdb.connect()
con.execute("INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs")
# The item whose footprint holds the point, from the stac-geoparquet index.
href = con.execute("""
    SELECT assets.data.href, assets.classes.href
    FROM read_parquet('https://data.source.coop/portolan-mirrors/landfire/fbfm40/items.parquet')
    WHERE ST_Contains(geometry, ST_Point(?, ?))
""", [lon, lat]).fetchone()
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
{'VALUE': 142, 'PIXELS': 343735469, 'FBFM40': 'SH2'}
```

Code 142 is `SH2`: "Moderate load, dry climate shrub." (LANDFIRE's FGDC metadata; the same text is the class's `description` in `classification:classes`).

## Maps

- `styles/landfire.json` (default): LANDFIRE classes and colours.
- `styles/fuel-type.json`: Fuel type (fuel model family).

The styles draw the RGBA overview COGs (about 611 m) over a light basemap. The overviews are
pictures; read codes from the 30 m items.

## Known limitations

- LANDFIRE's CONUS and Hawaii GeoTIFFs declare nodata 32767, but the cells outside the mapped area hold -9999 ("Fill-NoData" in the attribute table); their COGs declare -9999. The Alaska GeoTIFFs declare -32768, which their outside cells hold, and their COGs keep it. So nodata differs by region: read it from the item.
- The rasters are Int16, which a GeoTIFF colour table cannot cover, so the COGs carry no palette. The colours are in `classification:classes` (`color_hint`), the CSV, the styles and each item's `renders` (one discrete colormap per style).
- Each region has its own Albers equal-area projection (NAD83); Hawaii's has no EPSG code, so its items give `proj:projjson`.
- The overviews leave out the westernmost Aleutians, west of the 180th meridian (about 172 E to 180). The items keep them.
- LANDFIRE: "Disturbances that occurred after the end of the 2025 fiscal year are not accounted for within LF 2025 fuel products." (FGDC abstract.)

## License

CC0 1.0. The FGDC metadata states: "These data are marked with a Creative Common CC0 1.0 Universal License. These data are in the public domain and do not have any use constraints." Following the citation model on
LANDFIRE's [FAQ page](https://landfire.gov/faqs), cite this layer as: LANDFIRE: LANDFIRE LF 2025 40 Scott and Burgan Fire Behavior Fuel Models (FBFM40) layer. (2026, April - last update). U.S. Department of Interior, Geological Survey, and U.S. Department of Agriculture. [Online]. Available: https://landfire.gov/data/FullExtentDownloads. https://doi.org/10.5066/P1MAAYLC

## Provenance

Each item's `source` asset is LANDFIRE's zip, checked against the MD5 the download page
lists. `tools/convert.py` copies the GeoTIFF to a COG with `gdal_translate -of COG`
(DEFLATE, predictor 2, 512 px tiles, nearest-neighbour overviews) and checks that GDAL's
band checksum of the COG equals that of the source. The attribute CSV and FGDC
XML are copied byte for byte. Tracking issue: [portolan-data#125](https://github.com/portolan-sdi/portolan-data/issues/125).
