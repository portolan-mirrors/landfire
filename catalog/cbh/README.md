# LANDFIRE LF 2025 Forest Canopy Base Height (CBH)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/cbh/collection.json) · [Source repository](https://github.com/portolan-mirrors/landfire) · [Report a problem](https://github.com/portolan-mirrors/landfire/issues) · [Hosting repository](https://source.coop/portolan-mirrors/landfire)

LANDFIRE's 2025 Update (LF 2025) Forest Canopy Base Height (CBH) supplies information used in fire behavior models to determine the critical point at which a surface fire will transition to a crown fire in conjunction with other environmental factors (such as wind speed and moisture content). CBH data is continuous from 0 to 9.9 meters (to the nearest 0.1m) and describe the lowest point in a stand where there is enough available fuel (0.25in diameter) to propagate fire vertically through the canopy. Critical CBH is defined as the lowest point at which the Forest Canopy Bulk Density (CBD) is .012kg m-3. Under different scenarios of disturbance and based on previous research incorporating plot-level CBH calculations, CBH for disturbed areas is determined via a set of linear equations relating Forest Canopy Height (CH) and Cover (CC) to CBH. Linear equations for these calculations are derived from Forest Vegetation Simulator (FVS) scenario outputs. To designate disturbed areas where CBH is modified, the aggregated Annual Disturbance products from 2016 to 2025 in the LF Fuel Disturbance (FDist) product are used. All existing disturbances between 2016-2025 are represented in LF 2025, and the products are intended to be used in 2026 (the year of release). When using any product from the fuel product suite, users should consider adjusting fuel layers for disturbances that occurred after the end of the 2025 fiscal year (after September 30, 2025). Disturbances that occurred after the end of the 2025 fiscal year are not accounted for within LF 2025 fuel products.

LANDFIRE is a program of the U.S. Department of the Interior and the USDA Forest Service;
the USGS EROS Center produces the data. This collection mirrors LANDFIRE's
[CBH product](https://landfire.gov/fuel/cbh) from the [Full Extent Downloads](https://landfire.gov/data/FullExtentDownloads) page:
LF 2025 (version 2.6.0), published 2026-04-30
according to the FGDC metadata, which states the update frequency as "Annually".
See the [agent guide](AGENTS.md) for join keys, projections and recipes.

## Items

One item per region, each from one LANDFIRE zip, converted to a Cloud Optimized GeoTIFF
of the same 30 m Int16 codes. The counts below are generated from LANDFIRE's value
attribute tables by `tools/build_catalog.py`.

| Item | Region | COG size | Grid (rows x columns) | Nodata | Classes present | Mapped cells |
|---|---|---|---|---|---|---|
| [`cbh-conus`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/cbh/cbh-conus/cbh-conus.json) | Conterminous United States | 2.69 GB | 101,538 x 156,335 | -9999 | 100 | 9,795,530,328 |
| [`cbh-ak`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/cbh/cbh-ak/cbh-ak.json) | Alaska | 0.52 GB | 65,974 x 125,270 | -32768 | 99 | 2,118,408,226 |
| [`cbh-hi`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/cbh/cbh-hi/cbh-hi.json) | Hawaii | 8.0 MB | 12,600 x 20,385 | -9999 | 98 | 28,373,991 |

## Schema

Band 1 holds the CBH code (Int16). The cells outside the mapped area hold the nodata
value, which differs by region: see the table above and each item's `nodata`.

The stored value is meters x 10: multiply by 0.1 for m (the band's `raster:scale`). 0 is non-forested. Each item's data asset lists every code present in that region in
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
| 100 | CBH >= 10 meters | 10.1% |
| 3 | CBH = 00.3 meters | 4.4% |
| 8 | CBH = 00.8 meters | 1.3% |
| 7 | CBH = 00.7 meters | 1.2% |
| 5 | CBH = 00.5 meters | 1.1% |
| 10 | CBH = 01 meters | 0.9% |
| 20 | CBH = 02 meters | 0.9% |
| 6 | CBH = 00.6 meters | 0.9% |
| 46 | CBH = 04.6 meters | 0.8% |

## Quickstart

The CBH code and its attribute row at one point:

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
    FROM read_parquet('https://data.source.coop/portolan-mirrors/landfire/cbh/items.parquet')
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
{'VALUE': 0, 'PIXELS': 6701153779, 'METERSX10': 'Non-Forested', 'METERS': 'Non-Forested'}
```

## Maps

- `styles/bands.json` (default): Canopy base height in four bands.
- `styles/landfire.json`: LANDFIRE classes and colours.

The styles draw the RGBA overview COGs (about 611 m) over a light basemap. The overviews are
pictures; read codes from the 30 m items.

## Known limitations

- LANDFIRE's CONUS and Hawaii GeoTIFFs declare nodata 32767, but the cells outside the mapped area hold -9999 ("Fill-NoData" in the attribute table); their COGs declare -9999. The Alaska GeoTIFFs declare -32768, which their outside cells hold, and their COGs keep it. So nodata differs by region: read it from the item.
- The rasters are Int16, which a GeoTIFF colour table cannot cover, so the COGs carry no palette. The colours are in `classification:classes` (`color_hint`), the CSV, the styles and each item's `renders` (one discrete colormap per style).
- Each region has its own Albers equal-area projection (NAD83); Hawaii's has no EPSG code, so its items give `proj:projjson`.
- The overviews leave out the westernmost Aleutians, west of the 180th meridian (about 172 E to 180). The items keep them.
- LANDFIRE: "Disturbances that occurred after the end of the 2025 fiscal year are not accounted for within LF 2025 fuel products." (FGDC abstract.)
- LANDFIRE's colour for code 0 (non-forested) is black, so the `landfire` style reads dark where there is no forest; the default `bands` style draws it grey.

## License

CC0 1.0. The FGDC metadata states: "These data are marked with a Creative Common CC0 1.0 Universal License. These data are in the public domain and do not have any use constraints." Following the citation model on
LANDFIRE's [FAQ page](https://landfire.gov/faqs), cite this layer as: LANDFIRE: LANDFIRE LF 2025 Forest Canopy Base Height (CBH) layer. (2026, April - last update). U.S. Department of Interior, Geological Survey, and U.S. Department of Agriculture. [Online]. Available: https://landfire.gov/data/FullExtentDownloads. https://doi.org/10.5066/P1MAAYLC

## Provenance

Each item's `source` asset is LANDFIRE's zip, checked against the MD5 the download page
lists. `tools/convert.py` copies the GeoTIFF to a COG with `gdal_translate -of COG`
(DEFLATE, predictor 2, 512 px tiles, nearest-neighbour overviews) and checks that GDAL's
band checksum of the COG equals that of the source. The attribute CSV and FGDC
XML are copied byte for byte. Tracking issue: [portolan-data#125](https://github.com/portolan-sdi/portolan-data/issues/125).
