# Agent guide: LANDFIRE LF 2025 Forest Canopy Cover (CC)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/cc/collection.json) · [Source repository](https://github.com/portolan-mirrors/landfire) · [Report a problem](https://github.com/portolan-mirrors/landfire/issues) · [Hosting repository](https://source.coop/portolan-mirrors/landfire)

Read the [README](README.md) for what the data is. This guide is for querying it.

## Files and keys

- `items.parquet`: one row per region (`landfire:region` CONUS, AK, HI). `assets.data.href` is
  the COG, `assets.classes.href` the classes table, `assets.attributes.href` LANDFIRE's CSV.
- Raster band 1: the CC code, Int16. Nodata differs by region: read the item's
  `nodata` (CONUS -9999, AK -32768, HI -9999).
- Join key: the raster code equals `VALUE` in the classes Parquet and in the CSV. The class
  name is `CC_PERCENT`.
- `classification:classes` on each item's data asset gives `value`, `title` (LANDFIRE's
  name) and `color_hint` for every code in that region.

## Projection

Each region has its own CRS: an Albers equal-area conic on NAD83, 30 m cells. Transform a
point into the COG's CRS before you sample, as the recipe does; do not assume EPSG:5070 for
Alaska or Hawaii. The CONUS grid is 101,538 x
156,335 cells: read windows or overviews, never the
whole band.

## Recipes

The code and its attribute row at a point (the region is found from the index):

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

The classes present in Hawaii, largest first:

```sql
INSTALL httpfs; LOAD httpfs;
SELECT VALUE, "CC_PERCENT", PIXELS, round(PIXELS * 900 / 1e6, 1) AS km2
FROM read_parquet('https://data.source.coop/portolan-mirrors/landfire/cc/cc-hi/LF2025_CC_HI_classes.parquet')
ORDER BY PIXELS DESC
LIMIT 5;
```

Class area per region, from the three classes tables at once:

```sql
INSTALL httpfs; LOAD httpfs;
SELECT regexp_extract(filename, '_([A-Z]+)_classes', 1) AS region,
       count(*) AS classes, round(sum(PIXELS) * 900 / 1e6) AS mapped_km2
FROM read_parquet([
  'https://data.source.coop/portolan-mirrors/landfire/cc/cc-conus/LF2025_CC_CONUS_classes.parquet',
  'https://data.source.coop/portolan-mirrors/landfire/cc/cc-ak/LF2025_CC_AK_classes.parquet',
  'https://data.source.coop/portolan-mirrors/landfire/cc/cc-hi/LF2025_CC_HI_classes.parquet'
], filename = true)
GROUP BY region ORDER BY region;
```

## Quirks

- LANDFIRE's CONUS and Hawaii GeoTIFFs declare nodata 32767, but the cells outside the mapped area hold -9999 ("Fill-NoData" in the attribute table). Their COGs declare -9999. In `cc-conus`, 1,048,576 cells missing from LANDFIRE's GeoTIFF (they read as 32767, its declared nodata) are written as -9999, so that COG's band checksum differs from the source's; the conversion checked instead that every value's cell count in the COG equals the attribute table's. The Alaska GeoTIFFs declare -32768, which their outside cells hold, and their COGs keep it. So nodata differs by region: read it from the item.
- The rasters are Int16, which a GeoTIFF colour table cannot cover, so the COGs carry no palette. The colours are in `classification:classes` (`color_hint`), the CSV and the styles.
- Each region has its own Albers equal-area projection (NAD83); Hawaii's has no EPSG code, so its items give `proj:projjson`.
- The overviews leave out the westernmost Aleutians, west of the 180th meridian (about 172 E to 180). The items keep them.
- LANDFIRE: "Disturbances that occurred after the end of the 2025 fiscal year are not accounted for within LF 2025 fuel products." (FGDC abstract.)
- The FGDC metadata defines `CC_PERCENT` as "Display attribute. Canopy height meters * 10 (midpoints)", which does not match the column: it holds the canopy cover class (for example "Tree Cover >= 10 and < 20%"). The value is the class midpoint in percent (15 for 10 to under 20%). The FGDC value definitions also give "Non-Forested" as "5%"; this catalog does not publish them as class descriptions.

## Related collections

The other LANDFIRE LF 2025 layers in this catalog share the grids, so the same
cell indexes line up across layers within a region: [`fbfm40`](../fbfm40/collection.json), [`fbfm13`](../fbfm13/collection.json), [`cbh`](../cbh/collection.json), [`cbd`](../cbd/collection.json), [`evt`](../evt/collection.json), [`evc`](../evc/collection.json), [`evh`](../evh/collection.json).

## Provenance

`tools/convert.py` (download, MD5 check, COG, band checksum check), `tools/make_overview.py`
(overviews and thumbnail), `tools/build_catalog.py` (this file) in [https://github.com/portolan-mirrors/landfire](https://github.com/portolan-mirrors/landfire).
