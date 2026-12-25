# LANDFIRE LF 2025 13 Anderson Fire Behavior Fuel Models (FBFM13)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/fbfm13/collection.json) · [Source repository](https://github.com/portolan-mirrors/landfire) · [Report a problem](https://github.com/portolan-mirrors/landfire/issues) · [Hosting repository](https://source.coop/portolan-mirrors/landfire)

LANDFIRE's 2025 Update (LF 2025) 13 Anderson Fire Behavior Fuel Models (FBFM13) product represents distinct distributions of fuel loadings found among surface fuel components (live and dead), size classes, and fuel types (Anderson 1982). The fuel models are described by the most common fire carrying fuel type (grass, brush, timber, or slash), loading and surface area-to-volume ratio by size class and component, fuel bed depth, and moisture of extinction. LF FBFM13 can be used for fire spread related characteristic models. To create the FBFM13 product, expert rulesets were developed to understand how different types of disturbance would change pre-disturbance fuel models to post disturbance fuels, based on the severity and time since disturbance. These rulesets are represented in the LF Total Fuel Change (LFTFC) Tool and Database. In LF 2025, non-disturbed fuels have the same vegetation assignment as the LF 2016 Remap vegetation assignment. To designate disturbed areas where FBFM13 is modified, the aggregated Annual Disturbance products from 2016 to 2025 in the LF Fuel Disturbance (FDist) product are used. All existing disturbances between 2016-2025 are represented in LF 2025, and the products are intended to be used in 2026 (the year of release). When using any product from the LF 2025 fuel product suite, users should consider adjusting fuel layers for disturbances that occurred after the end of the 2025 fiscal year (after September 30, 2025). Disturbances that occurred after the end of the 2025 fiscal year are not accounted for within LF 2025 fuel products.

LANDFIRE is a program of the U.S. Department of the Interior and the USDA Forest Service;
the USGS EROS Center produces the data. This collection mirrors LANDFIRE's
[FBFM13 product](https://landfire.gov/fuel/fbfm13) from the [Full Extent Downloads](https://landfire.gov/data/FullExtentDownloads) page:
LF 2025 (version 2.6.0), published 2026-04-30
according to the FGDC metadata, which states the update frequency as "Annually". The class definitions follow [Anderson (1982), Aids to determining fuel models for estimating fire behavior, INT-GTR-122](https://doi.org/10.2737/INT-GTR-122).
See the [agent guide](AGENTS.md) for join keys, projections and recipes.

## Items

One item per region, each from one LANDFIRE zip, converted to a Cloud Optimized GeoTIFF
of the same 30 m Int16 codes. The counts below are generated from LANDFIRE's value
attribute tables by `tools/build_catalog.py`.

| Item | Region | COG size | Grid (rows x columns) | Nodata | Classes present | Mapped cells |
|---|---|---|---|---|---|---|
| [`fbfm13-conus`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/fbfm13/fbfm13-conus/fbfm13-conus.json) | Conterminous United States | 2.62 GB | 101,538 x 156,335 | -9999 | 17 | 9,795,530,328 |
| [`fbfm13-ak`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/fbfm13/fbfm13-ak/fbfm13-ak.json) | Alaska | 0.51 GB | 65,974 x 125,270 | -32768 | 12 | 2,118,408,226 |
| [`fbfm13-hi`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/fbfm13/fbfm13-hi/fbfm13-hi.json) | Hawaii | 7.5 MB | 12,600 x 20,385 | -9999 | 10 | 28,373,991 |

## Schema

Band 1 holds the FBFM13 code (Int16). The cells outside the mapped area hold the nodata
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
| 5 | FBFM5: Low intensity fires, young, green shrubs with little dead material, fuels consist of litter from understory. | 23.0% |
| 2 | FBFM2: Burns fine, herbaceous fuels, stand is curing or dead, may produce fire brands on oak or pine stands. | 17.7% |
| 8 | FBFM8: Slow, ground burning fires, closed canopy stands with short needle conifers or hardwoods, litter consists mainly of needles and leaves, with little undergrowth, occasional flares with concentrated fuels. | 13.9% |
| 93 | Agriculture: Agriculture. | 11.6% |
| 9 | FBFM9: Longer flames, quicker surface fires, closed canopy stand of long-needles or hardwoods, rolling leaves in fall can cause spotting, dead-down material can cause occasional crowning. | 10.8% |
| 98 | Water: Water. | 7.7% |
| 10 | FBFM10: Surface and ground fire more intense, dead-down fuels more abundant, frequent crowning and spotting causing fire control to be more difficult. | 5.1% |
| 91 | Urban: Urban. | 3.9% |
| 99 | Barren: Barren. | 3.3% |
| 3 | FBFM3: Most intense fire of grass group, spreads quickly with wind, one third of stand dead or cured, stands average 3ft tall. | 1.0% |

## Quickstart

The FBFM13 code and its attribute row at one point:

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
    FROM read_parquet('https://data.source.coop/portolan-mirrors/landfire/fbfm13/items.parquet')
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
{'VALUE': 5, 'PIXELS': 2006029869, 'FBFM13': 'FBFM5'}
```

Code 5 is `FBFM5`: "Low intensity fires, young, green shrubs with little dead material, fuels consist of litter from understory." (LANDFIRE's FGDC metadata; the same text is the class's `description` in `classification:classes`).

## Maps

- `styles/landfire.json` (default): LANDFIRE classes and colours.
- `styles/fuel-group.json`: Fuel group (Anderson's four groups).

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
LANDFIRE's [FAQ page](https://landfire.gov/faqs), cite this layer as: LANDFIRE: LANDFIRE LF 2025 13 Anderson Fire Behavior Fuel Models (FBFM13) layer. (2026, April - last update). U.S. Department of Interior, Geological Survey, and U.S. Department of Agriculture. [Online]. Available: https://landfire.gov/data/FullExtentDownloads. https://doi.org/10.5066/P1MAAYLC

## Provenance

Each item's `source` asset is LANDFIRE's zip, checked against the MD5 the download page
lists. `tools/convert.py` copies the GeoTIFF to a COG with `gdal_translate -of COG`
(DEFLATE, predictor 2, 512 px tiles, nearest-neighbour overviews) and checks that GDAL's
band checksum of the COG equals that of the source. The attribute CSV and FGDC
XML are copied byte for byte. Tracking issue: [portolan-data#125](https://github.com/portolan-sdi/portolan-data/issues/125).
