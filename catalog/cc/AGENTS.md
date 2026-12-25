# Agent guide: LANDFIRE LF 2025 Forest Canopy Cover (CC)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/cc/collection.json) · [Source repository](https://github.com/portolan-mirrors/landfire) · [Report a problem](https://github.com/portolan-mirrors/landfire/issues) · [Hosting repository](https://source.coop/portolan-mirrors/landfire)

The files, keys, projections and quirks every layer shares are in the
[catalog agent guide](../AGENTS.md); the [README](README.md) has the point quickstart.
This guide covers what is particular to CC. In LANDFIRE's words (FGDC abstract):
"Forest Canopy Cover (CC) describes the percent cover of the tree canopy in a stand."

## Decoding CC

- The class name is the `CC_PERCENT` column of the classes Parquet and the CSV, joined on `VALUE`; `classification:classes` on each item's data asset carries it as `title`.
- The `bands` style groups the codes: Canopy cover in two bands of LANDFIRE's classes: 15 to 45 (cover from 10 to under 50%) and 55 to 95 (50 to 100%), with 0 non-forested. The split at 50% is this mirror's; LANDFIRE publishes ten-point classes.
- Classes present per region: CONUS 10, AK 10, HI 10.

## Recipe: area by bands in CONUS

```sql
INSTALL httpfs; LOAD httpfs;
SELECT CASE
            WHEN VALUE BETWEEN 0 AND 0 THEN 'Non-forested'
            WHEN VALUE BETWEEN 15 AND 45 THEN '10 to under 50% cover'
            WHEN VALUE BETWEEN 55 AND 95 THEN '50 to 100% cover'
            ELSE 'other' END AS "group",
       round(sum(PIXELS) * 900 / 1e6) AS km2,
       round(100 * sum(PIXELS) / sum(sum(PIXELS)) OVER (), 1) AS pct
FROM read_parquet('https://data.source.coop/portolan-mirrors/landfire/cc/cc-conus/LF2025_CC_CONUS_classes.parquet')
GROUP BY ALL ORDER BY km2 DESC;
```

## Quirks of this layer

- In `cc-conus`, 1,048,576 cells missing from LANDFIRE's GeoTIFF (they read as 32767, its declared nodata) are written as -9999, so that COG's band checksum differs from the source's; the conversion checked instead that every value's cell count in the COG equals the attribute table's.
- LANDFIRE: "Disturbances that occurred after the end of the 2025 fiscal year are not accounted for within LF 2025 fuel products." (FGDC abstract.)
- The FGDC metadata defines `CC_PERCENT` as "Display attribute. Canopy height meters * 10 (midpoints)", which does not match the column: it holds the canopy cover class (for example "Tree Cover >= 10 and < 20%"). The value is the class midpoint in percent (15 for 10 to under 20%). The FGDC value definitions also give "Non-Forested" as "5%"; this catalog does not publish them as class descriptions.

## Related collections

[`evc`](../evc/collection.json) holds existing vegetation cover, by life form. Every layer in the [catalog](../README.md) shares CC's grid in each region, so one cell index reads the same place in all eight.
