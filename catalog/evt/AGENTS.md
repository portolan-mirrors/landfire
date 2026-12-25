# Agent guide: LANDFIRE LF 2025 Existing Vegetation Type (EVT)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/evt/collection.json) · [Source repository](https://github.com/portolan-mirrors/landfire) · [Report a problem](https://github.com/portolan-mirrors/landfire/issues) · [Hosting repository](https://source.coop/portolan-mirrors/landfire)

The files, keys, projections and quirks every layer shares are in the
[catalog agent guide](../AGENTS.md); the [README](README.md) has the point quickstart.
This guide covers what is particular to EVT. In LANDFIRE's words (FGDC abstract):
"Existing Vegetation Type (EVT) represents the current distribution of the terrestrial Ecological Systems classification developed by NatureServe for the western hemisphere."

## Decoding EVT

- The class name is the `EVT_NAME` column of the classes Parquet and the CSV, joined on `VALUE`; `classification:classes` on each item's data asset carries it as `title`.
- Coarser columns, with their FGDC definitions: `EVT_LF` ("EVT lifeform."), `EVT_PHYS` ("EVT physiognomy."), `EVT_GP_N` ("EVT group name."), `EVT_FUEL` and `EVT_FUEL_N` ("EVT fuel code.", "EVT fuel name.") and `SAF_SRM` ("Crosswalk to Society of American Foresters and Society of Range Management cover types.").
- The `lifeform` style groups the codes: The `EVT_LF` column of LANDFIRE's attribute CSV: the life form of each type.
- Classes present per region: CONUS 830, AK 131, HI 58.

## Recipe: area by lifeform in CONUS

```sql
INSTALL httpfs; LOAD httpfs;
SELECT "EVT_LF" AS "group",
       round(sum(PIXELS) * 900 / 1e6) AS km2,
       round(100 * sum(PIXELS) / sum(sum(PIXELS)) OVER (), 1) AS pct
FROM read_parquet('https://data.source.coop/portolan-mirrors/landfire/evt/evt-conus/LF2025_EVT_CONUS_classes.parquet')
GROUP BY ALL ORDER BY km2 DESC;
```

## Quirks of this layer

- The attribute CSV is LANDFIRE's national EVT list, so it holds types from every region; the `classes` table holds only the types present.

## Related collections

[`fbfm40`](../fbfm40/collection.json) holds the fuel models; its FGDC abstract says non-disturbed fuels keep the LF 2016 Remap vegetation assignment. Every layer in the [catalog](../README.md) shares EVT's grid in each region, so one cell index reads the same place in all eight.
