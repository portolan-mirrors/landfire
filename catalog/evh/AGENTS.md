# Agent guide: LANDFIRE LF 2025 Existing Vegetation Height (EVH)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/evh/collection.json) · [Source repository](https://github.com/portolan-mirrors/landfire) · [Report a problem](https://github.com/portolan-mirrors/landfire/issues) · [Hosting repository](https://source.coop/portolan-mirrors/landfire)

The files, keys, projections and quirks every layer shares are in the
[catalog agent guide](../AGENTS.md); the [README](README.md) has the point quickstart.
This guide covers what is particular to EVH. In LANDFIRE's words (FGDC abstract):
"Existing Vegetation Height (EVH) represents the average height of the dominant vegetation for a 30-m cell."

## Decoding EVH

- The class name is the `CLASSNAMES` column of the classes Parquet and the CSV, joined on `VALUE`; `classification:classes` on each item's data asset carries it as `title`.
- The `lifeform` style groups the codes: The life form that the height code measures. The FGDC metadata defines the codes: "101 to 199 - Tree heights 1 meter to 99 meters or greater. 201 to 230 - Shrub heights - 1 meter to 3 meters or greater. 301 to 310 - Herb heights - 0.1 meter to 1 meter or greater." Codes 11 to 100 are land cover with no height value; see the CSV for each.
- Classes present per region: CONUS 103, AK 85, HI 76.

## Recipe: area by lifeform in CONUS

```sql
INSTALL httpfs; LOAD httpfs;
SELECT CASE
            WHEN VALUE BETWEEN 11 AND 100 THEN 'Other land cover (codes 11-100)'
            WHEN VALUE BETWEEN 101 AND 199 THEN 'Tree height (101-199)'
            WHEN VALUE BETWEEN 201 AND 299 THEN 'Shrub height (201-299)'
            WHEN VALUE BETWEEN 301 AND 399 THEN 'Herb height (301-399)'
            ELSE 'other' END AS "group",
       round(sum(PIXELS) * 900 / 1e6) AS km2,
       round(100 * sum(PIXELS) / sum(sum(PIXELS)) OVER (), 1) AS pct
FROM read_parquet('https://data.source.coop/portolan-mirrors/landfire/evh/evh-conus/LF2025_EVH_CONUS_classes.parquet')
GROUP BY ALL ORDER BY km2 DESC;
```

Codes 101 to 399 carry the value itself (tree height in metres is the code less 100; shrub and herb height in metres is the code less 200 or 300, divided by 10; LANDFIRE's class names, such as
`Shrub Height = 2.1 meters` for 221, state it). Open-ended codes have no exact
value: 230 ("Shrub Height >= 3.0 meters"), 310 ("Herb Height >= 1 meter"). The area-weighted mean by life form in CONUS leaves them out and gives their
share:

```sql
INSTALL httpfs; LOAD httpfs;
SELECT CASE VALUE // 100 WHEN 1 THEN 'tree' WHEN 2 THEN 'shrub' ELSE 'herb' END AS lifeform,
       round(sum((CASE WHEN VALUE < 200 THEN VALUE - 100 ELSE (VALUE % 100) / 10.0 END) * PIXELS) FILTER (WHERE VALUE NOT IN (230, 310))
             / sum(PIXELS) FILTER (WHERE VALUE NOT IN (230, 310)), 1) AS mean_m,
       round(100 * coalesce(sum(PIXELS) FILTER (WHERE VALUE IN (230, 310)), 0)
             / sum(PIXELS), 1) AS pct_open_ended,
       round(sum(PIXELS) * 900 / 1e6) AS km2
FROM read_parquet('https://data.source.coop/portolan-mirrors/landfire/evh/evh-conus/LF2025_EVH_CONUS_classes.parquet')
WHERE VALUE BETWEEN 101 AND 399
GROUP BY ALL ORDER BY lifeform;
```

## Quirks of this layer

- None beyond the shared ones.

## Related collections

[`evc`](../evc/collection.json) holds the cover of the same life forms. Every layer in the [catalog](../README.md) shares EVH's grid in each region, so one cell index reads the same place in all eight.
