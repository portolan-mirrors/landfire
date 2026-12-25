# Agent guide: LANDFIRE LF 2025 Forest Canopy Base Height (CBH)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/cbh/collection.json) · [Source repository](https://github.com/portolan-mirrors/landfire) · [Report a problem](https://github.com/portolan-mirrors/landfire/issues) · [Hosting repository](https://source.coop/portolan-mirrors/landfire)

The files, keys, projections and quirks every layer shares are in the
[catalog agent guide](../AGENTS.md); the [README](README.md) has the point quickstart.
This guide covers what is particular to CBH. In LANDFIRE's words (FGDC abstract):
"Forest Canopy Base Height (CBH) supplies information used in fire behavior models to determine the critical point at which a surface fire will transition to a crown fire in conjunction with other environmental factors (such as wind speed and moisture content)."

## Decoding CBH

- The class name is the `METERS` column of the classes Parquet and the CSV, joined on `VALUE`; `classification:classes` on each item's data asset carries it as `title`.
- The code is meters x 10: `code * 0.1` is m; 0 is non-forested.
- The `bands` style groups the codes: Canopy base height in four bands, from the stored value (metres x 10): 0 is non-forested, 1 to 10 is up to 1 m, 11 to 20 up to 2 m, 21 to 40 up to 4 m, 41 to 100 above 4 m (100 is LANDFIRE's "CBH >= 10 meters"). The bands are this mirror's, chosen to split the value range; LANDFIRE publishes no bands.
- Classes present per region: CONUS 100, AK 99, HI 98.

## Recipe: area by bands in CONUS

```sql
INSTALL httpfs; LOAD httpfs;
SELECT CASE
            WHEN VALUE BETWEEN 0 AND 0 THEN 'Non-forested'
            WHEN VALUE BETWEEN 1 AND 10 THEN '0.1 to 1 m'
            WHEN VALUE BETWEEN 11 AND 20 THEN '1.1 to 2 m'
            WHEN VALUE BETWEEN 21 AND 40 THEN '2.1 to 4 m'
            WHEN VALUE BETWEEN 41 AND 100 THEN '4.1 m and above'
            ELSE 'other' END AS "group",
       round(sum(PIXELS) * 900 / 1e6) AS km2,
       round(100 * sum(PIXELS) / sum(sum(PIXELS)) OVER (), 1) AS pct
FROM read_parquet('https://data.source.coop/portolan-mirrors/landfire/cbh/cbh-conus/LF2025_CBH_CONUS_classes.parquet')
GROUP BY ALL ORDER BY km2 DESC;
```

Code 100 is open-ended (LANDFIRE's "CBH >= 10 meters"), so no mean over all forested cells is
exact. This gives the mean of the forested cells below it, in m (code times
`raster:scale` 0.1), and the share of forested cells in code 100, in CONUS:

```sql
INSTALL httpfs; LOAD httpfs;
SELECT round(sum(VALUE * PIXELS) FILTER (WHERE VALUE < 100)
             / sum(PIXELS) FILTER (WHERE VALUE < 100) * 0.1, 3) AS mean_below_top,
       round(100 * sum(PIXELS) FILTER (WHERE VALUE = 100) / sum(PIXELS), 1) AS pct_top
FROM read_parquet('https://data.source.coop/portolan-mirrors/landfire/cbh/cbh-conus/LF2025_CBH_CONUS_classes.parquet')
WHERE VALUE > 0;
```

## Quirks of this layer

- LANDFIRE: "Disturbances that occurred after the end of the 2025 fiscal year are not accounted for within LF 2025 fuel products." (FGDC abstract.)
- LANDFIRE's colour for code 0 (non-forested) is black, so the `landfire` style reads dark where there is no forest; the default `bands` style draws it grey.

## Related collections

[`cbd`](../cbd/collection.json) holds canopy bulk density, the other crown fire input. Every layer in the [catalog](../README.md) shares CBH's grid in each region, so one cell index reads the same place in all eight.
