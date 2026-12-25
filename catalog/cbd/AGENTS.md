# Agent guide: LANDFIRE LF 2025 Forest Canopy Bulk Density (CBD)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/cbd/collection.json) · [Source repository](https://github.com/portolan-mirrors/landfire) · [Report a problem](https://github.com/portolan-mirrors/landfire/issues) · [Hosting repository](https://source.coop/portolan-mirrors/landfire)

The files, keys, projections and quirks every layer shares are in the
[catalog agent guide](../AGENTS.md); the [README](README.md) has the point quickstart.
This guide covers what is particular to CBD. In LANDFIRE's words (FGDC abstract):
"Forest Canopy Bulk Density (CBD) describes the mass of available canopy fuel per unit canopy volume that would burn in a crown fire."

## Decoding CBD

- The class name is the `KGM3` column of the classes Parquet and the CSV, joined on `VALUE`; `classification:classes` on each item's data asset carries it as `title`.
- The code is kg/m^3 x 100: `code * 0.01` is kg/m^3; 0 is non-forested.
- The `bands` style groups the codes: Canopy bulk density in four bands, from the stored value (kg/m^3 x 100): 0 is non-forested, 1 to 5 is up to 0.05 kg/m^3, 6 to 10 up to 0.10, 11 to 20 up to 0.20, 21 to 45 above 0.20 (45 is LANDFIRE's "CBD >= 0.45 kg/m^3"). The bands are this mirror's, chosen to split the value range; LANDFIRE publishes no bands.
- Classes present per region: CONUS 32, AK 20, HI 17.

## Recipe: area by bands in CONUS

```sql
INSTALL httpfs; LOAD httpfs;
SELECT CASE
            WHEN VALUE BETWEEN 0 AND 0 THEN 'Non-forested'
            WHEN VALUE BETWEEN 1 AND 5 THEN '0.01 to 0.05 kg/m^3'
            WHEN VALUE BETWEEN 6 AND 10 THEN '0.06 to 0.10 kg/m^3'
            WHEN VALUE BETWEEN 11 AND 20 THEN '0.11 to 0.20 kg/m^3'
            WHEN VALUE BETWEEN 21 AND 45 THEN '0.21 kg/m^3 and above'
            ELSE 'other' END AS "group",
       round(sum(PIXELS) * 900 / 1e6) AS km2,
       round(100 * sum(PIXELS) / sum(sum(PIXELS)) OVER (), 1) AS pct
FROM read_parquet('https://data.source.coop/portolan-mirrors/landfire/cbd/cbd-conus/LF2025_CBD_CONUS_classes.parquet')
GROUP BY ALL ORDER BY km2 DESC;
```

Code 45 is open-ended (LANDFIRE's "CBD >= 0.45 kg/m^3"), so no mean over all forested cells is
exact. This gives the mean of the forested cells below it, in kg/m^3 (code times
`raster:scale` 0.01), and the share of forested cells in code 45, in CONUS:

```sql
INSTALL httpfs; LOAD httpfs;
SELECT round(sum(VALUE * PIXELS) FILTER (WHERE VALUE < 45)
             / sum(PIXELS) FILTER (WHERE VALUE < 45) * 0.01, 3) AS mean_below_top,
       round(100 * sum(PIXELS) FILTER (WHERE VALUE = 45) / sum(PIXELS), 1) AS pct_top
FROM read_parquet('https://data.source.coop/portolan-mirrors/landfire/cbd/cbd-conus/LF2025_CBD_CONUS_classes.parquet')
WHERE VALUE > 0;
```

## Quirks of this layer

- LANDFIRE: "Disturbances that occurred after the end of the 2025 fiscal year are not accounted for within LF 2025 fuel products." (FGDC abstract.)
- LANDFIRE's colour for code 0 (non-forested) is black, so the `landfire` style reads dark where there is no forest; the default `bands` style draws it grey.

## Related collections

[`cbh`](../cbh/collection.json) holds canopy base height, the other crown fire input. Every layer in the [catalog](../README.md) shares CBD's grid in each region, so one cell index reads the same place in all eight.
