# Agent guide: LANDFIRE fuels and vegetation

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/catalog.json) · [Source repository](https://github.com/portolan-mirrors/landfire) · [Report a problem](https://github.com/portolan-mirrors/landfire/issues) · [Hosting repository](https://source.coop/portolan-mirrors/landfire)

Eight collections, one per LANDFIRE layer: `fbfm40`, `fbfm13`, `cbh`, `cbd`, `cc`, `evt`, `evc`, `evh`. Each has three
items, one per region (`<layer>-conus`, `<layer>-ak`, `<layer>-hi`), and an `items.parquet`
index at `https://data.source.coop/portolan-mirrors/landfire/<layer>/items.parquet`. Read each collection's agent guide for its codes.

## The fuel model at a point

The Scott and Burgan fuel model (FBFM40) at the Santa Monica Mountains, California, with its attribute row. The index finds
the region, and the point is transformed into that region's Albers CRS before sampling:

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

## Every layer at a point

The same cell in all eight layers: the layers of one region share one grid.

```python
import rasterio
from rasterio.warp import transform

lon, lat = -118.75, 34.08
base = "https://data.source.coop/portolan-mirrors/landfire"
for layer in ['fbfm40', 'fbfm13', 'cbh', 'cbd', 'cc', 'evt', 'evc', 'evh']:
    url = f"{base}/{layer}/{layer}-conus/LF2025_{layer.upper()}_CONUS.tif"
    with rasterio.open(url) as ds:
        (x,), (y,) = transform("EPSG:4326", ds.crs, [lon], [lat])
        print(layer, int(next(ds.sample([(x, y)]))[0]))
```

## Files and keys

- `<layer>/items.parquet`: one row per region (`landfire:region` CONUS, AK, HI).
  `assets.data.href` is the COG, `assets.classes.href` the classes table (one row per code
  present, with `PIXELS`), `assets.attributes.href` LANDFIRE's CSV, `assets.metadata.href`
  the FGDC XML.
- Raster band 1 holds the layer's Int16 code. Join key: the code equals `VALUE` in the
  classes Parquet and in the CSV. Each item's data asset lists its codes in
  `classification:classes`.
- CBH and CBD store scaled integers (metres x 10, kg/m^3 x 100); the band's `raster:scale`
  converts.

## Projection

Each region has its own CRS, an Albers equal-area conic on NAD83 with 30 m cells, shared by
all eight layers. Transform a point into the COG's CRS before you sample, as the recipes do;
do not assume EPSG:5070 for Alaska or Hawaii. The CONUS grid is
101,538 x 156,335 cells: read windows or overviews, never the whole band.

## Quirks

- LANDFIRE's CONUS and Hawaii GeoTIFFs declare nodata 32767, but the cells outside the mapped area hold -9999 ("Fill-NoData" in the attribute table); their COGs declare -9999. The Alaska GeoTIFFs declare -32768, which their outside cells hold, and their COGs keep it. So nodata differs by region: read it from the item.
- The rasters are Int16, which a GeoTIFF colour table cannot cover, so the COGs carry no palette. The colours are in `classification:classes` (`color_hint`), the CSV, the styles and each item's `renders` (one discrete colormap per style).
- Each region has its own Albers equal-area projection (NAD83); Hawaii's has no EPSG code, so its items give `proj:projjson`.
- The overviews leave out the westernmost Aleutians, west of the 180th meridian (about 172 E to 180). The items keep them.

## All 24 items in one query

```sql
INSTALL httpfs; LOAD httpfs;
SELECT collection, id, "landfire:region", assets.data."file:size" AS bytes
FROM read_parquet(['https://data.source.coop/portolan-mirrors/landfire/fbfm40/items.parquet', 'https://data.source.coop/portolan-mirrors/landfire/fbfm13/items.parquet', 'https://data.source.coop/portolan-mirrors/landfire/cbh/items.parquet', 'https://data.source.coop/portolan-mirrors/landfire/cbd/items.parquet', 'https://data.source.coop/portolan-mirrors/landfire/cc/items.parquet', 'https://data.source.coop/portolan-mirrors/landfire/evt/items.parquet', 'https://data.source.coop/portolan-mirrors/landfire/evc/items.parquet', 'https://data.source.coop/portolan-mirrors/landfire/evh/items.parquet'], union_by_name = true)
ORDER BY collection, id;
```

## Provenance

`tools/convert.py` (download, MD5 check, COG, band checksum check), `tools/make_overview.py`
(overviews, thumbnails, point samples) and `tools/build_catalog.py` (every document here) in
[https://github.com/portolan-mirrors/landfire](https://github.com/portolan-mirrors/landfire); see its AGENTS.md. Source: LANDFIRE's
[Full Extent Downloads](https://landfire.gov/data/FullExtentDownloads).
