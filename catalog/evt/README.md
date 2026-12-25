# LANDFIRE LF 2025 Existing Vegetation Type (EVT)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/evt/collection.json) · [Source repository](https://github.com/portolan-mirrors/landfire) · [Report a problem](https://github.com/portolan-mirrors/landfire/issues) · [Hosting repository](https://source.coop/portolan-mirrors/landfire)

LANDFIRE's 2025 Update (LF 2025) Existing Vegetation Type (EVT) represents the current distribution of the terrestrial Ecological Systems classification developed by NatureServe for the western hemisphere. In this context, a terrestrial ecological system is defined as a group of plant community types that tend to co-occur within landscapes with similar ecological processes, substrates, and/or environmental gradients. See the EVT product page (https://landfire.gov/vegetation/evt) for more information about ecological systems and NVC classifications. EVT is mapped using decision tree models, field data, Landsat imagery, topography, and biophysical gradient data. Decision tree models are developed separately for tree, shrub, and herbaceous lifeforms which are then used to produce a lifeform specific EVT product. These models are generated for each Environmental Protection Agency (EPA) Level III Ecoregion (https://www.epa.gov/eco-research/ecoregions). Riparian, alpine, sparse, and other site-specific EVTs are constrained by predetermined masks. In LF 2025, the vegetation products are updated using rulesets similar to LF 2024 Update (https://landfire.gov/data/lf2024) but only for 2025 disturbances since prior disturbances were brought current using machine learning and 2023 satellite imagery during the LF 2023 Update (https://landfire.gov/data/lf2023). LF uses EVT as an input for LF 2025 Fuel Vegetation Type (FVT).

LANDFIRE is a program of the U.S. Department of the Interior and the USDA Forest Service;
the USGS EROS Center produces the data. This collection mirrors LANDFIRE's
[EVT product](https://landfire.gov/vegetation/evt) from the [Full Extent Downloads](https://landfire.gov/data/FullExtentDownloads) page:
LF 2025 (version 2.6.0), published 2026-04-30
according to the FGDC metadata, which states the update frequency as "Annually".
See the [agent guide](AGENTS.md) for join keys, projections and recipes.

## Items

One item per region, each from one LANDFIRE zip, converted to a Cloud Optimized GeoTIFF
of the same 30 m Int16 codes. The counts below are generated from LANDFIRE's value
attribute tables by `tools/build_catalog.py`.

| Item | Region | COG size | Grid (rows x columns) | Nodata | Classes present | Mapped cells |
|---|---|---|---|---|---|---|
| [`evt-conus`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/evt/evt-conus/evt-conus.json) | Conterminous United States | 4.25 GB | 101,538 x 156,335 | -9999 | 830 | 9,795,530,328 |
| [`evt-ak`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/evt/evt-ak/evt-ak.json) | Alaska | 0.85 GB | 65,974 x 125,270 | -32768 | 131 | 2,118,408,226 |
| [`evt-hi`](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/evt/evt-hi/evt-hi.json) | Hawaii | 8.7 MB | 12,600 x 20,385 | -9999 | 58 | 28,373,991 |

## Schema

Band 1 holds the EVT code (Int16). The cells outside the mapped area hold the nodata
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
| 7292 | Open Water | 7.7% |
| 7974 | Eastern Cool Temperate Row Crop | 4.1% |
| 7964 | Western Cool Temperate Row Crop | 3.0% |
| 7977 | Eastern Cool Temperate Pasture and Hayland | 2.6% |
| 7299 | Developed-Roads | 2.4% |
| 7141 | Northwestern Great Plains Mixedgrass Prairie | 2.3% |
| 7080 | Inter-Mountain Basins Big Sagebrush Shrubland | 1.8% |
| 7149 | Western Great Plains Shortgrass Prairie | 1.5% |
| 9322 | Southeastern North American Temperate Forest Plantation | 1.5% |
| 4465 | Western North American Boreal Mesic Scrub Birch-Willow Shrubland | 1.5% |

## Quickstart

The EVT code and its attribute row at one point:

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
    FROM read_parquet('https://data.source.coop/portolan-mirrors/landfire/evt/items.parquet')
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
{'VALUE': 7110, 'PIXELS': 15812729, 'EVT_NAME': 'Southern California Dry-Mesic Chaparral', 'LFRDB': 7110, 'EVT_FUEL': 2110, 'EVT_FUEL_N': 'Sh Southern California Dry-Mesic Chaparral', 'EVT_LF': 'Shrub', 'EVT_PHYS': 'Shrubland', 'EVT_GP': 607, 'EVT_GP_N': 'Chaparral', 'SAF_SRM': 'SRM 206: Chamise Chaparral', 'EVT_ORDER': 'Shrub-dominated', 'EVT_CLASS': 'Shrubland', 'EVT_SBCLS': 'Evergreen shrubland'}
```

## Maps

- `styles/landfire.json` (default): LANDFIRE classes and colours.
- `styles/lifeform.json`: Life form (EVT_LF).

The styles draw the RGBA overview COGs (about 611 m) over a light basemap. The overviews are
pictures; read codes from the 30 m items.

## Known limitations

- LANDFIRE's CONUS and Hawaii GeoTIFFs declare nodata 32767, but the cells outside the mapped area hold -9999 ("Fill-NoData" in the attribute table); their COGs declare -9999. The Alaska GeoTIFFs declare -32768, which their outside cells hold, and their COGs keep it. So nodata differs by region: read it from the item.
- The rasters are Int16, which a GeoTIFF colour table cannot cover, so the COGs carry no palette. The colours are in `classification:classes` (`color_hint`), the CSV, the styles and each item's `renders` (one discrete colormap per style).
- Each region has its own Albers equal-area projection (NAD83); Hawaii's has no EPSG code, so its items give `proj:projjson`.
- The overviews leave out the westernmost Aleutians, west of the 180th meridian (about 172 E to 180). The items keep them.
- The attribute CSV is LANDFIRE's national EVT list, so it holds types from every region; the `classes` table holds only the types present.

## License

CC0 1.0. The FGDC metadata states: "These data are marked with a Creative Common CC0 1.0 Universal License. These data are in the public domain and do not have any use constraints." Following the citation model on
LANDFIRE's [FAQ page](https://landfire.gov/faqs), cite this layer as: LANDFIRE: LANDFIRE LF 2025 Existing Vegetation Type (EVT) layer. (2026, April - last update). U.S. Department of Interior, Geological Survey, and U.S. Department of Agriculture. [Online]. Available: https://landfire.gov/data/FullExtentDownloads. https://doi.org/10.5066/P1MAAYLC

## Provenance

Each item's `source` asset is LANDFIRE's zip, checked against the MD5 the download page
lists. `tools/convert.py` copies the GeoTIFF to a COG with `gdal_translate -of COG`
(DEFLATE, predictor 2, 512 px tiles, nearest-neighbour overviews) and checks that GDAL's
band checksum of the COG equals that of the source. The attribute CSV and FGDC
XML are copied byte for byte. Tracking issue: [portolan-data#125](https://github.com/portolan-sdi/portolan-data/issues/125).
