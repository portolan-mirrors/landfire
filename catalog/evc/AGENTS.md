# Agent guide: LANDFIRE LF 2025 Existing Vegetation Cover (EVC)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/landfire/evc/collection.json) · [Source repository](https://github.com/portolan-mirrors/landfire) · [Report a problem](https://github.com/portolan-mirrors/landfire/issues) · [Hosting repository](https://source.coop/portolan-mirrors/landfire)

The files, keys, projections and quirks every layer shares are in the
[catalog agent guide](../AGENTS.md); the [README](README.md) has the point quickstart.
This guide covers what is particular to EVC. In LANDFIRE's words (FGDC abstract):
"Existing Vegetation Cover (EVC) represents the vertically projected percent cover of the live canopy for a 30-m cell."

## Decoding EVC

- The class name is the `CLASSNAMES` column of the classes Parquet and the CSV, joined on `VALUE`; `classification:classes` on each item's data asset carries it as `title`.
- The `lifeform` style groups the codes: The life form that the cover code measures. The FGDC metadata defines the codes: "Tree cover 10 to 100%. Shrub cover 10 to 100%. Herb cover 10 to 100%." in the 101-199, 201-299 and 301-399 ranges. Codes 11 to 100 are land cover with no cover value (water, snow and ice, developed, barren, agriculture and sparse vegetation); see the CSV for each.
- Classes present per region: CONUS 265, AK 233, HI 238.

## Recipe: area by lifeform in CONUS

```sql
INSTALL httpfs; LOAD httpfs;
SELECT CASE
            WHEN VALUE BETWEEN 11 AND 100 THEN 'Other land cover (codes 11-100)'
            WHEN VALUE BETWEEN 101 AND 199 THEN 'Tree cover (101-199)'
            WHEN VALUE BETWEEN 201 AND 299 THEN 'Shrub cover (201-299)'
            WHEN VALUE BETWEEN 301 AND 399 THEN 'Herb cover (301-399)'
            ELSE 'other' END AS "group",
       round(sum(PIXELS) * 900 / 1e6) AS km2,
       round(100 * sum(PIXELS) / sum(sum(PIXELS)) OVER (), 1) AS pct
FROM read_parquet('https://data.source.coop/portolan-mirrors/landfire/evc/evc-conus/LF2025_EVC_CONUS_classes.parquet')
GROUP BY ALL ORDER BY km2 DESC;
```

Codes 101 to 399 carry the value itself (the cover in percent is the code less 100, 200 or 300; LANDFIRE's class names, such as
`Shrub Cover = 21%` for 221, state it). Open-ended codes have no exact
value: 199 ("Tree Cover >= 99%"), 399 ("Herb Cover >= 99%"). The area-weighted mean by life form in CONUS leaves them out and gives their
share:

```sql
INSTALL httpfs; LOAD httpfs;
SELECT CASE VALUE // 100 WHEN 1 THEN 'tree' WHEN 2 THEN 'shrub' ELSE 'herb' END AS lifeform,
       round(sum((VALUE % 100) * PIXELS) FILTER (WHERE VALUE NOT IN (199, 399))
             / sum(PIXELS) FILTER (WHERE VALUE NOT IN (199, 399)), 1) AS mean_pct,
       round(100 * coalesce(sum(PIXELS) FILTER (WHERE VALUE IN (199, 399)), 0)
             / sum(PIXELS), 1) AS pct_open_ended,
       round(sum(PIXELS) * 900 / 1e6) AS km2
FROM read_parquet('https://data.source.coop/portolan-mirrors/landfire/evc/evc-conus/LF2025_EVC_CONUS_classes.parquet')
WHERE VALUE BETWEEN 101 AND 399
GROUP BY ALL ORDER BY lifeform;
```

## Quirks of this layer

- None beyond the shared ones.

## Related collections

[`evh`](../evh/collection.json) holds the height of the same life forms. Every layer in the [catalog](../README.md) shares EVC's grid in each region, so one cell index reads the same place in all eight.
