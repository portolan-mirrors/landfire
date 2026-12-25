# LANDFIRE LF 2025 Forest Canopy Cover (CC)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/cc/collection.json) · [Source repository](https://github.com/portolan-mirrors/landfire) · [Report a problem](https://github.com/portolan-mirrors/landfire/issues) · [Hosting repository](https://source.coop/portolan-mirrors/landfire)

LANDFIRE's 2025 Update (LF 2025) Forest Canopy Cover (CC) describes the percent cover of the tree canopy in a stand. CC is a vertical projection of the tree canopy cover onto an imaginary horizontal plane. In fire behavior models, CC supplies information to determine the probability of crown fire initiation, provides input in the spotting model, and aids in calculating wind reductions and fuel moisture conditioning. To create CC, LANDFIRE’s Existing Vegetation Cover (EVC) product must be produced first. EVC is a continuous scaled product which assigns cover to all life forms in the LF data. CC is then derived from EVC by assigning bins of 10% for fuel production and use in fire behavior software. CC is used in the calculation of Forest Canopy Bulk Density (CBD) and Base Height (CBH). To designate disturbed areas where CC is modified, the aggregated Annual Disturbance products from 2016 to 2025 in the LF Fuel Disturbance (FDist) product are used. All existing disturbances between 2016-2025 are represented in LF 2025, and the products are intended to be used in 2026 (the year of release). When using any product from the fuel product suite, users should consider adjusting fuel layers for disturbances that occurred after the end of the 2025 fiscal year (after September 30, 2025). Disturbances that occurred after the end of the 2025 fiscal year are not accounted for within LF 2025 fuel products.

LANDFIRE is a program of the U.S. Department of the Interior and the USDA Forest Service;
the USGS EROS Center produces the data. This collection mirrors LANDFIRE's
[CC product](https://landfire.gov/fuel/cc) from the [Full Extent Downloads](https://landfire.gov/data/FullExtentDownloads) page:
LF 2025 (version 2.6.0), published 2026-04-30
according to the FGDC metadata, which states the update frequency as "Annually".
See the [agent guide](AGENTS.md) for join keys, projections and recipes.

## Items

One item per region, each from one LANDFIRE zip, converted to a Cloud Optimized GeoTIFF
of the same 30 m Int16 codes. The counts below are generated from LANDFIRE's value
attribute tables by `tools/build_catalog.py`.

| Item | Region | COG size | Grid (rows x columns) | Nodata | Classes present | Mapped cells |
|---|---|---|---|---|---|---|
| [`cc-conus`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/cc/cc-conus/cc-conus.json) | Conterminous United States | 2.06 GB | 101,538 x 156,335 | -9999 | 10 | 9,795,530,328 |
| [`cc-ak`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/cc/cc-ak/cc-ak.json) | Alaska | 0.39 GB | 65,974 x 125,270 | -32768 | 10 | 2,118,408,226 |
| [`cc-hi`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/cc/cc-hi/cc-hi.json) | Hawaii | 7.7 MB | 12,600 x 20,385 | -9999 | 10 | 28,373,991 |

## Schema

Band 1 holds the CC code (Int16). The cells outside the mapped area hold the nodata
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
| 0 | Non-Forested | 69.4% |
| 75 | Tree Cover >= 70 and < 80% | 6.3% |
| 65 | Tree Cover >= 60 and < 70% | 4.8% |
| 55 | Tree Cover >= 50 and < 60% | 4.2% |
| 45 | Tree Cover >= 40 and < 50% | 3.9% |
| 35 | Tree Cover >= 30 and < 40% | 3.2% |
| 15 | Tree Cover >= 10 and < 20% | 2.9% |
| 25 | Tree Cover >= 20 and < 30% | 2.6% |
| 85 | Tree Cover >= 80 and < 90% | 2.5% |
| 95 | Tree Cover >= 90 and <= 100% | 0.2% |

## Quickstart

The CC code and its attribute row at one point:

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
    FROM read_parquet('https://data.source.coop/portolan-mirrors/landfire/cc/items.parquet')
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
{'VALUE': 0, 'PIXELS': 6701153779, 'CC_PERCENT': 'Non-Forested'}
```

## Maps

- `styles/landfire.json` (default): LANDFIRE classes and colours.
- `styles/bands.json`: Canopy cover: open and closed.

The styles draw the RGBA overview COGs (about 611 m) over a light basemap. The overviews are
pictures; read codes from the 30 m items.

## Known limitations

- LANDFIRE's CONUS and Hawaii GeoTIFFs declare nodata 32767, but the cells outside the mapped area hold -9999 ("Fill-NoData" in the attribute table); their COGs declare -9999. The Alaska GeoTIFFs declare -32768, which their outside cells hold, and their COGs keep it. So nodata differs by region: read it from the item.
- The rasters are Int16, which a GeoTIFF colour table cannot cover, so the COGs carry no palette. The colours are in `classification:classes` (`color_hint`), the CSV, the styles and each item's `renders` (one discrete colormap per style).
- Each region has its own Albers equal-area projection (NAD83); Hawaii's has no EPSG code, so its items give `proj:projjson`.
- The overviews leave out the westernmost Aleutians, west of the 180th meridian (about 172 E to 180). The items keep them.
- In `cc-conus`, 1,048,576 cells missing from LANDFIRE's GeoTIFF (they read as 32767, its declared nodata) are written as -9999, so that COG's band checksum differs from the source's; the conversion checked instead that every value's cell count in the COG equals the attribute table's.
- LANDFIRE: "Disturbances that occurred after the end of the 2025 fiscal year are not accounted for within LF 2025 fuel products." (FGDC abstract.)
- The FGDC metadata defines `CC_PERCENT` as "Display attribute. Canopy height meters * 10 (midpoints)", which does not match the column: it holds the canopy cover class (for example "Tree Cover >= 10 and < 20%"). The value is the class midpoint in percent (15 for 10 to under 20%). The FGDC value definitions also give "Non-Forested" as "5%"; this catalog does not publish them as class descriptions.

## License

CC0 1.0. The FGDC metadata states: "These data are marked with a Creative Common CC0 1.0 Universal License. These data are in the public domain and do not have any use constraints." Following the citation model on
LANDFIRE's [FAQ page](https://landfire.gov/faqs), cite this layer as: LANDFIRE: LANDFIRE LF 2025 Forest Canopy Cover (CC) layer. (2026, April - last update). U.S. Department of Interior, Geological Survey, and U.S. Department of Agriculture. [Online]. Available: https://landfire.gov/data/FullExtentDownloads. https://doi.org/10.5066/P1MAAYLC

## Provenance

Each item's `source` asset is LANDFIRE's zip, checked against the MD5 the download page
lists. `tools/convert.py` copies the GeoTIFF to a COG with `gdal_translate -of COG`
(DEFLATE, predictor 2, 512 px tiles, nearest-neighbour overviews) and checks that GDAL's
band checksum of the COG equals that of the source. In `cc-conus`, 1,048,576 cells missing from LANDFIRE's GeoTIFF (they read as 32767, its declared nodata) are written as -9999, so that COG's band checksum differs from the source's; the conversion checked instead that every value's cell count in the COG equals the attribute table's. The attribute CSV and FGDC
XML are copied byte for byte. Tracking issue: [portolan-data#125](https://github.com/portolan-sdi/portolan-data/issues/125).
