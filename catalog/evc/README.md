# LANDFIRE LF 2025 Existing Vegetation Cover (EVC)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/evc/collection.json) · [Source repository](https://github.com/portolan-mirrors/landfire) · [Report a problem](https://github.com/portolan-mirrors/landfire/issues) · [Hosting repository](https://source.coop/portolan-mirrors/landfire)

LANDFIRE's 2025 Update (LF 2025) Existing Vegetation Cover (EVC) represents the vertically projected percent cover of the live canopy for a 30-m cell. EVC is produced separately for tree, shrub, and herbaceous lifeforms. Training data depicting percentages of canopy cover are obtained from plot-level ground-based visual assessments and lidar observations. These are combined with Landsat imagery (from multiple seasons), to inform models built independently for each lifeform. Tree, shrub, and herbaceous lifeforms each have a potential range from 10% to 100% (cover values less than 10% are binned into the 10% value). The three independent lifeform datasets are merged into a single product based on the dominant lifeform of each pixel. The EVC product is then reconciled through QA/QC measures to ensure lifeform is synchronized with Existing Vegetation Height (EVH). In LF 2025, the vegetation products are updated using rulesets similar to LF 2024 Update (https://landfire.gov/data/lf2024) but only for 2025 disturbances since prior disturbances were brought current using machine learning and 2023 satellite imagery during the LF 2023 Update (https://landfire.gov/data/lf2023). LF uses EVC as an input for LF 2025 Fuel Vegetation Cover (FVC).

LANDFIRE is a program of the U.S. Department of the Interior and the USDA Forest Service;
the USGS EROS Center produces the data. This collection mirrors LANDFIRE's
[EVC product](https://landfire.gov/vegetation/evc) from the [Full Extent Downloads](https://landfire.gov/data/FullExtentDownloads) page:
LF 2025 (version 2.6.0), published 2026-04-30
according to the FGDC metadata, which states the update frequency as "Annually".
See the [agent guide](AGENTS.md) for join keys, projections and recipes.

## Items

One item per region, each from one LANDFIRE zip, converted to a Cloud Optimized GeoTIFF
of the same 30 m Int16 codes. The counts below are generated from LANDFIRE's value
attribute tables by `tools/build_catalog.py`.

| Item | Region | COG size | Grid (rows x columns) | Nodata | Classes present | Mapped cells |
|---|---|---|---|---|---|---|
| [`evc-conus`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/evc/evc-conus/evc-conus.json) | Conterminous United States | 9.24 GB | 101,538 x 156,335 | -9999 | 265 | 9,795,530,328 |
| [`evc-ak`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/evc/evc-ak/evc-ak.json) | Alaska | 1.86 GB | 65,974 x 125,270 | -32768 | 233 | 2,118,408,226 |
| [`evc-hi`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/evc/evc-hi/evc-hi.json) | Hawaii | 22.5 MB | 12,600 x 20,385 | -9999 | 238 | 28,373,991 |

## Schema

Band 1 holds the EVC code (Int16). The cells outside the mapped area hold the nodata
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
| 64 | NASS-Row Crop | 7.9% |
| 11 | Open Water | 7.7% |
| 25 | Developed-Roads | 2.4% |
| 31 | Barren | 2.2% |
| 68 | NASS-Wheat | 1.4% |
| 82 | Cultivated Crops | 1.3% |
| 231 | Shrub Cover = 31% | 1.1% |
| 229 | Shrub Cover = 29% | 1.1% |
| 228 | Shrub Cover = 28% | 1.1% |
| 226 | Shrub Cover = 26% | 1.1% |

## Quickstart

The EVC code and its attribute row at one point:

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
    FROM read_parquet('https://data.source.coop/portolan-mirrors/landfire/evc/items.parquet')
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
{'VALUE': 241, 'PIXELS': 10279916, 'CLASSNAMES': 'Shrub Cover = 41%'}
```

## Maps

- `styles/landfire.json` (default): LANDFIRE classes and colours.
- `styles/lifeform.json`: Life form of the cover class.

The styles draw the RGBA overview COGs (about 611 m) over a light basemap. The overviews are
pictures; read codes from the 30 m items.

## Known limitations

- LANDFIRE's CONUS and Hawaii GeoTIFFs declare nodata 32767, but the cells outside the mapped area hold -9999 ("Fill-NoData" in the attribute table). Their COGs declare -9999; no cell value changed. The Alaska GeoTIFFs declare -32768, which their outside cells hold, and their COGs keep it. So nodata differs by region: read it from the item.
- The rasters are Int16, which a GeoTIFF colour table cannot cover, so the COGs carry no palette. The colours are in `classification:classes` (`color_hint`), the CSV and the styles.
- Each region has its own Albers equal-area projection (NAD83); Hawaii's has no EPSG code, so its items give `proj:projjson`.
- The overviews leave out Alaska's Aleutians east of 180 degrees. The items keep them.
- LANDFIRE: "Disturbances that occurred after the end of the 2025 fiscal year are not accounted for within LF 2025 fuel products." (FGDC abstract.)

## License

CC0 1.0. The FGDC metadata states: "These data are marked with a Creative Common CC0 1.0 Universal License. These data are in the public domain and do not have any use constraints." Following the citation model on
LANDFIRE's [FAQ page](https://landfire.gov/faqs), cite this layer as: LANDFIRE: LANDFIRE LF 2025 Existing Vegetation Cover (EVC) layer. (2026, April - last update). U.S. Department of Interior, Geological Survey, and U.S. Department of Agriculture. [Online]. Available: https://landfire.gov/data/FullExtentDownloads. https://doi.org/10.5066/P1MAAYLC

## Provenance

Each item's `source` asset is LANDFIRE's zip, checked against the MD5 the download page
lists. `tools/convert.py` copies the GeoTIFF to a COG with `gdal_translate -of COG`
(DEFLATE, predictor 2, 512 px tiles, nearest-neighbour overviews) and checks that GDAL's
band checksum of the COG equals that of the source. The attribute CSV and FGDC XML are copied
byte for byte. Tracking issue: [portolan-data#125](https://github.com/portolan-sdi/portolan-data/issues/125).
