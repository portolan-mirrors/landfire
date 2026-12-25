# LANDFIRE LF 2025 Forest Canopy Bulk Density (CBD)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/cbd/collection.json) · [Source repository](https://github.com/portolan-mirrors/landfire) · [Report a problem](https://github.com/portolan-mirrors/landfire/issues) · [Hosting repository](https://source.coop/portolan-mirrors/landfire)

LANDFIRE's 2025 Update (LF 2025) Forest Canopy Bulk Density (CBD) describes the mass of available canopy fuel per unit canopy volume that would burn in a crown fire. A spatially explicit map of CBD supplies information used in fire behavior models to determine the spread characteristics of active crown fires across the landscape. CBD for disturbed and non-disturbed areas is determined via a general linear model (GLM) relating LF’s Forest Canopy Height (CH) and Cover (CC) to CBD (Reeves et al 2009). To designate disturbed areas where CBD is modified, the aggregated Annual Disturbance products from 2016 to 2025 in the LF Fuel Disturbance (FDist) product are used. All existing disturbances between 2016-2025 are represented in LF 2025, and the products are intended to be used in 2026 (the year of release). When using any product from the fuel product suite, users should consider adjusting fuel layers for disturbances that occurred after the end of the 2025 fiscal year (after September 30, 2025). Disturbances that occurred after the end of the 2025 fiscal year are not accounted for within LF 2025 fuel products.

LANDFIRE is a program of the U.S. Department of the Interior and the USDA Forest Service;
the USGS EROS Center produces the data. This collection mirrors LANDFIRE's
[CBD product](https://landfire.gov/fuel/cbd) from the [Full Extent Downloads](https://landfire.gov/data/FullExtentDownloads) page:
LF 2025 (version 2.6.0), published 2026-04-30
according to the FGDC metadata, which states the update frequency as "Annually".
See the [agent guide](AGENTS.md) for join keys, projections and recipes.

## Items

One item per region, each from one LANDFIRE zip, converted to a Cloud Optimized GeoTIFF
of the same 30 m Int16 codes. The counts below are generated from LANDFIRE's value
attribute tables by `tools/build_catalog.py`.

| Item | Region | COG size | Grid (rows x columns) | Nodata | Classes present | Mapped cells |
|---|---|---|---|---|---|---|
| [`cbd-conus`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/cbd/cbd-conus/cbd-conus.json) | Conterminous United States | 2.10 GB | 101,538 x 156,335 | -9999 | 32 | 9,795,530,328 |
| [`cbd-ak`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/cbd/cbd-ak/cbd-ak.json) | Alaska | 0.43 GB | 65,974 x 125,270 | -32768 | 20 | 2,118,408,226 |
| [`cbd-hi`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/cbd/cbd-hi/cbd-hi.json) | Hawaii | 4.9 MB | 12,600 x 20,385 | -9999 | 17 | 28,373,991 |

## Schema

Band 1 holds the CBD code (Int16). The cells outside the mapped area hold the nodata
value, which differs by region: see the table above and each item's `nodata`.

The stored value is kg/m^3 x 100: multiply by 0.01 for kg/m^3 (the band's `raster:scale`). 0 is non-forested. Each item's data asset lists every code present in that region in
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
| 1 | CBD = 0.01 kg/m^3 | 10.8% |
| 5 | CBD = 0.05 kg/m^3 | 4.9% |
| 6 | CBD = 0.06 kg/m^3 | 2.3% |
| 16 | CBD = 0.16 kg/m^3 | 2.2% |
| 11 | CBD = 0.11 kg/m^3 | 2.0% |
| 22 | CBD = 0.22 kg/m^3 | 1.7% |
| 8 | CBD = 0.08 kg/m^3 | 1.7% |
| 9 | CBD = 0.09 kg/m^3 | 1.1% |
| 12 | CBD = 0.12 kg/m^3 | 1.0% |

## Quickstart

The CBD code and its attribute row at one point:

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
    FROM read_parquet('https://data.source.coop/portolan-mirrors/landfire/cbd/items.parquet')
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
{'VALUE': 0, 'PIXELS': 6701153779, 'KGM3_X_100': 'Non-Forested', 'KGM3': 'Non-Forested'}
```

## Maps

- `styles/bands.json` (default): Canopy bulk density in four bands.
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
LANDFIRE's [FAQ page](https://landfire.gov/faqs), cite this layer as: LANDFIRE: LANDFIRE LF 2025 Forest Canopy Bulk Density (CBD) layer. (2026, April - last update). U.S. Department of Interior, Geological Survey, and U.S. Department of Agriculture. [Online]. Available: https://landfire.gov/data/FullExtentDownloads. https://doi.org/10.5066/P1MAAYLC

## Provenance

Each item's `source` asset is LANDFIRE's zip, checked against the MD5 the download page
lists. `tools/convert.py` copies the GeoTIFF to a COG with `gdal_translate -of COG`
(DEFLATE, predictor 2, 512 px tiles, nearest-neighbour overviews) and checks that GDAL's
band checksum of the COG equals that of the source. The attribute CSV and FGDC
XML are copied byte for byte. Tracking issue: [portolan-data#125](https://github.com/portolan-sdi/portolan-data/issues/125).
