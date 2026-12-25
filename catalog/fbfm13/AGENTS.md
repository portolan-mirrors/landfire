# Agent guide: LANDFIRE LF 2025 13 Anderson Fire Behavior Fuel Models (FBFM13)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/fbfm13/collection.json) · [Source repository](https://github.com/portolan-mirrors/landfire) · [Report a problem](https://github.com/portolan-mirrors/landfire/issues) · [Hosting repository](https://source.coop/portolan-mirrors/landfire)

The files, keys, projections and quirks every layer shares are in the
[catalog agent guide](../AGENTS.md); the [README](README.md) has the point quickstart.
This guide covers what is particular to FBFM13. In LANDFIRE's words (FGDC abstract):
"13 Anderson Fire Behavior Fuel Models (FBFM13) product represents distinct distributions of fuel loadings found among surface fuel components (live and dead), size classes, and fuel types (Anderson 1982)."

## Decoding FBFM13

- The class name is the `FBFM13` column of the classes Parquet and the CSV, joined on `VALUE`; `classification:classes` on each item's data asset carries it as `title`.
- Each class's `description` is LANDFIRE's FGDC definition of the fuel model; Anderson (1982), Aids to determining fuel models for estimating fire behavior, INT-GTR-122 (https://doi.org/10.2737/INT-GTR-122) defines the models.
- The `fuel-group` style groups the codes: Anderson's ([1982](https://doi.org/10.2737/INT-GTR-122)) four fuel groups: models 1 to 3 are grass, 4 to 7 shrub (chaparral and shrub fields), 8 to 10 timber litter and 11 to 13 logging slash. LANDFIRE codes 91 to 99 are not Anderson models: they mark nonburnable land.
- Classes present per region: CONUS 17, AK 12, HI 10.

## Recipe: area by fuel-group in CONUS

```sql
INSTALL httpfs; LOAD httpfs;
SELECT CASE
            WHEN VALUE BETWEEN 1 AND 3 THEN 'Grass (1-3)'
            WHEN VALUE BETWEEN 4 AND 7 THEN 'Shrub (4-7)'
            WHEN VALUE BETWEEN 8 AND 10 THEN 'Timber litter (8-10)'
            WHEN VALUE BETWEEN 11 AND 13 THEN 'Slash (11-13)'
            WHEN VALUE BETWEEN 91 AND 99 THEN 'Nonburnable (91-99)'
            ELSE 'other' END AS "group",
       round(sum(PIXELS) * 900 / 1e6) AS km2,
       round(100 * sum(PIXELS) / sum(sum(PIXELS)) OVER (), 1) AS pct
FROM read_parquet('https://data.source.coop/portolan-mirrors/landfire/fbfm13/fbfm13-conus/LF2025_FBFM13_CONUS_classes.parquet')
GROUP BY ALL ORDER BY km2 DESC;
```

## Quirks of this layer

- LANDFIRE: "Disturbances that occurred after the end of the 2025 fiscal year are not accounted for within LF 2025 fuel products." (FGDC abstract.)

## Related collections

[`fbfm40`](../fbfm40/collection.json) holds the same surface fuels in Scott and Burgan's 40 models. Every layer in the [catalog](../README.md) shares FBFM13's grid in each region, so one cell index reads the same place in all eight.
