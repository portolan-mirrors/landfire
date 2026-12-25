# LANDFIRE LF 2025 Existing Vegetation Height (EVH)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/evh/collection.json) · [Source repository](https://github.com/portolan-mirrors/landfire) · [Report a problem](https://github.com/portolan-mirrors/landfire/issues) · [Hosting repository](https://source.coop/portolan-mirrors/landfire)

LANDFIRE's 2025 Update (LF 2025) Existing Vegetation Height (EVH) represents the average height of the dominant vegetation for a 30-m cell. EVH is produced separately for tree, shrub, and herbaceous lifeforms using training data depicting the weighted average height by species cover and Existing Vegetation Type (EVT) lifeform. Decision tree models using field reference data, lidar, and Landsat imagery are developed separately for each lifeform, then lifeform specific height class layers are merged along with land cover into a single EVH product based on the dominant lifeform of each pixel. EVH ranges are continuous for the herbaceous lifeform category ranging from 0.1 to 1 meter with decimeter increments, 0.1 to 3 meters for shrub lifeform, and 1 to 99 meters for tree lifeform. If the height values of each lifeform exceed the continuous value range, they are binned into the appropriate maximum height class. EVH is then reconciled through QA/QC measures to ensure lifeform is synchronized with Existing Vegetation Cover (EVC). In LF 2025, the vegetation products are updated using rulesets similar to LF 2024 Update (https://landfire.gov/data/lf2024) but only for 2025 disturbances since prior disturbances were brought current using machine learning and 2023 satellite imagery during the LF 2023 Update (https://landfire.gov/data/lf2023). LF uses EVH as an input for LF 2025 Fuel Vegetation Height (FVH).

LANDFIRE is a program of the U.S. Department of the Interior and the USDA Forest Service;
the USGS EROS Center produces the data. This collection mirrors LANDFIRE's
[EVH product](https://landfire.gov/vegetation/evh) from the [Full Extent Downloads](https://landfire.gov/data/FullExtentDownloads) page:
LF 2025 (version 2.6.0), published 2026-04-30
according to the FGDC metadata, which states the update frequency as "Annually".
See the [agent guide](AGENTS.md) for join keys, projections and recipes.

## Items

One item per region, each from one LANDFIRE zip, converted to a Cloud Optimized GeoTIFF
of the same 30 m Int16 codes. The counts below are generated from LANDFIRE's value
attribute tables by `tools/build_catalog.py`.

| Item | Region | COG size | Grid (rows x columns) | Nodata | Classes present | Mapped cells |
|---|---|---|---|---|---|---|
| [`evh-conus`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/evh/evh-conus/evh-conus.json) | Conterminous United States | 6.16 GB | 101,538 x 156,335 | -9999 | 103 | 9,795,530,328 |
| [`evh-ak`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/evh/evh-ak/evh-ak.json) | Alaska | 1.22 GB | 65,974 x 125,270 | -32768 | 85 | 2,118,408,226 |
| [`evh-hi`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/evh/evh-hi/evh-hi.json) | Hawaii | 15.4 MB | 12,600 x 20,385 | -9999 | 76 | 28,373,991 |

## Schema

Band 1 holds the EVH code (Int16). The cells outside the mapped area hold the nodata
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
| 303 | Herb Height = 0.3 meter | 5.5% |
| 304 | Herb Height = 0.4 meter | 3.6% |
| 302 | Herb Height = 0.2 meter | 3.4% |
| 202 | Shrub Height = 0.2 meter | 2.9% |
| 203 | Shrub Height = 0.3 meter | 2.7% |
| 204 | Shrub Height = 0.4 meter | 2.6% |
| 310 | Herb Height >= 1 meter | 2.4% |
| 25 | Developed-Roads | 2.4% |

## Quickstart

The EVH code and its attribute row at one point:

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
    FROM read_parquet('https://data.source.coop/portolan-mirrors/landfire/evh/items.parquet')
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
{'VALUE': 221, 'PIXELS': 13748606, 'CLASSNAMES': 'Shrub Height = 2.1 meters'}
```

## Maps

- `styles/landfire.json` (default): LANDFIRE classes and colours.
- `styles/lifeform.json`: Life form of the height class.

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
LANDFIRE's [FAQ page](https://landfire.gov/faqs), cite this layer as: LANDFIRE: LANDFIRE LF 2025 Existing Vegetation Height (EVH) layer. (2026, April - last update). U.S. Department of Interior, Geological Survey, and U.S. Department of Agriculture. [Online]. Available: https://landfire.gov/data/FullExtentDownloads. https://doi.org/10.5066/P1MAAYLC

## Provenance

Each item's `source` asset is LANDFIRE's zip, checked against the MD5 the download page
lists. `tools/convert.py` copies the GeoTIFF to a COG with `gdal_translate -of COG`
(DEFLATE, predictor 2, 512 px tiles, nearest-neighbour overviews) and checks that GDAL's
band checksum of the COG equals that of the source. The attribute CSV and FGDC XML are copied
byte for byte. Tracking issue: [portolan-data#125](https://github.com/portolan-sdi/portolan-data/issues/125).
