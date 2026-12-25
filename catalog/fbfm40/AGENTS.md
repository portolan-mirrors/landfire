# Agent guide: LANDFIRE LF 2025 40 Scott and Burgan Fire Behavior Fuel Models (FBFM40)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/fbfm40/collection.json) · [Source repository](https://github.com/portolan-mirrors/landfire) · [Report a problem](https://github.com/portolan-mirrors/landfire/issues) · [Hosting repository](https://source.coop/portolan-mirrors/landfire)

The files, keys, projections and quirks every layer shares are in the
[catalog agent guide](../AGENTS.md); the [README](README.md) has the point quickstart.
This guide covers what is particular to FBFM40. In LANDFIRE's words (FGDC abstract):
"40 Scott and Burgan Fire Behavior Fuel Models (FBFM40) product represents distinct distributions of fuel loadings found among surface fuel components (live and dead), size classes, and fuel types (Scott and Burgan 2005)."

## Decoding FBFM40

- The class name is the `FBFM40` column of the classes Parquet and the CSV, joined on `VALUE`; `classification:classes` on each item's data asset carries it as `title`.
- Each class's `description` is LANDFIRE's FGDC definition of the fuel model; Scott and Burgan (2005), Standard fire behavior fuel models, RMRS-GTR-153 (https://doi.org/10.2737/RMRS-GTR-153) defines the models.
- The `fuel-type` style groups the codes: The fuel model's family, the letters of its code: Scott and Burgan ([2005](https://doi.org/10.2737/RMRS-GTR-153)) group the 40 models by the fuel type that carries the fire, and number each family in its own hundred.
- Classes present per region: CONUS 44, AK 37, HI 35.

## Recipe: area by fuel-type in CONUS

```sql
INSTALL httpfs; LOAD httpfs;
SELECT CASE
            WHEN VALUE BETWEEN 91 AND 99 THEN 'NB: nonburnable'
            WHEN VALUE BETWEEN 101 AND 109 THEN 'GR: grass'
            WHEN VALUE BETWEEN 121 AND 124 THEN 'GS: grass-shrub'
            WHEN VALUE BETWEEN 141 AND 149 THEN 'SH: shrub'
            WHEN VALUE BETWEEN 161 AND 165 THEN 'TU: timber-understory'
            WHEN VALUE BETWEEN 181 AND 189 THEN 'TL: timber litter'
            WHEN VALUE BETWEEN 201 AND 204 THEN 'SB: slash-blowdown'
            ELSE 'other' END AS "group",
       round(sum(PIXELS) * 900 / 1e6) AS km2,
       round(100 * sum(PIXELS) / sum(sum(PIXELS)) OVER (), 1) AS pct
FROM read_parquet('https://data.source.coop/portolan-mirrors/landfire/fbfm40/fbfm40-conus/LF2025_FBFM40_CONUS_classes.parquet')
GROUP BY ALL ORDER BY km2 DESC;
```

## Quirks of this layer

- LANDFIRE: "Disturbances that occurred after the end of the 2025 fiscal year are not accounted for within LF 2025 fuel products." (FGDC abstract.)

## Related collections

[`fbfm13`](../fbfm13/collection.json) holds the same surface fuels in Anderson's 13 models. Every layer in the [catalog](../README.md) shares FBFM40's grid in each region, so one cell index reads the same place in all eight.
