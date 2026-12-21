---
name: fused-zonal-stats
description: Use when a user gives farm or field polygons and wants statistics per field from satellite or land-cover rasters on Fused, such as NDVI through a season from HLS or the crop grown each year from the USDA Cropland Data Layer, with `fused.catalog.imagery(..., output="stats")`. Covers asking which dataset, loading and cleaning the polygons, checking coverage, choosing between the analytics widget and a UDF, splitting large or spread-out farm sets, mapping the result and reading it.
---

# Zonal stats for farms on Fused

`fused.catalog.imagery(collection, farms, output="stats")` returns one row per polygon, in input order, with the polygon's own columns and a list per statistic holding one value per date. There is no scene search, download or tiling. One call works for any collection that `fused.catalog.list()` lists.

- Example canvas: https://www.fused.io/canvas/fc_fused/hls_zonal_stats_showcase. Row 1 is the analytics widget. Row 2 is the `farm_zonal_stats` UDF and a dashboard that takes a link to the user's farms.
- API: https://docs.fused.io/python-sdk/api-reference/catalog#imagery
- Rules for every Fused task: https://docs.fused.io/skills/SKILL.md

## 1. Ask before you compute

The user gives you farms. Before running anything, confirm these four things. Propose the defaults and wait for an OK.

1. **Where the farms are.** Accept an `s3://` path, an `https://` link, a file they upload, or a table or UDF that returns polygons. Formats: GeoJSON, GeoParquet, GeoPackage or a zipped shapefile.
2. **Which dataset.**
   - Default for farms in the US: NDVI from `hls2-s30` (bands `red` and `nir`, 30 m) plus the crop each year from `usda-cdl` (band `cropland`, 30 m).
   - For anything else, show the readable rows of `fused.catalog.list()`: `name`, `bands`, `time_min`, `time_max`, `cadence`, `resolution_m`.
3. **Which dates.**
   - NDVI: one growing season, for example `"2025-04/2025-10"`.
   - Crops: the last ten years, for example `"2016/2025"`.
4. **Which statistics.**
   - `mean` for value bands such as reflectance.
   - `mode` and `counts` for class bands such as `cropland`.

## 2. Load and clean the polygons

Read the farms inside a UDF. Then:

- **Reproject** to EPSG:4326 if needed. A frame in another CRS is also reprojected for the call.
- **Keep one Polygon per farm.** A MultiPolygon is refused: `explode()` it, or keep its largest part. Run `make_valid` on invalid shapes and drop empty ones.
- **Keep the user's id or name column**, so the results join back.
- **Check sizes.** A polygon includes a pixel when the pixel's centre is inside it. At 30 m, a 1 ha field holds about 11 pixels, and a field smaller than about 0.1 ha may hold none.
- **Simplify** any polygon over a few thousand vertices. One geometry may have at most 100,000 vertices, and one call a few hundred thousand.

## 3. Check coverage with one farm

Run one farm for one month before the full set. If its `system_time_start` list is empty, the collection has no scenes there for those dates. Tell the user, and don't retry.

- `usda-cdl` covers the contiguous US only.
- `hls2-s30` currently returns scenes for US farms. Outside the US the check above may come back empty.

## 4. Pick the tool: analytics widget or UDF

| Situation | Use |
|---|---|
| A first look: one area, a few hundred to a few thousand farms | The `analytics` widget on a canvas |
| The result feeds a dashboard, an HTTP client or another UDF | A UDF |
| Several datasets combined into one table, such as NDVI and crops | A UDF |
| More than 4,096 farms, or farms far apart | A UDF with the farms split into groups (section 5) |
| Tens of thousands of farms or more | A batch job that writes Parquet per group |

**The analytics widget** needs no code:

1. Connect a node that returns polygons.
2. Pick datasets and bands, statistics, dates, a composite and cloud masking. Press Run.
3. Read the results as a map with a time slider, a chart against the median farm, or a table. The Code panel holds the same call as a UDF.

It sends up to 4,096 polygons per request and batches beyond that. Use it to check a dataset and its settings, then move the code into a UDF.

**A UDF** makes one `fused.catalog.imagery` call per dataset over the same farms and runs them in parallel threads. Realtime UDF runs stop at 120 s. Wrap the work in `@fused.cache`, so that a re-run with other parameters reads the stored result.

## 5. Split large or spread-out farm sets

- **Limits per call.** One call takes at most 4,096 polygons and about 6 MB of polygons. A larger call is refused before it is sent, and the error says how many groups fit.
- **What drives cost.** Cost grows with the area the farms span more than with their count: 100 or 900 farms in one clump cost about the same.
- **The rule:** `groups = max(ceil(n / 1000), ceil(bbox_km2 / 3000))`.

To split:

1. Sort the farms by `farms.geometry.hilbert_distance()`.
2. `np.array_split` the positions into that many groups.
3. Read each group in a thread (up to about 8), or with `udf.map` when there are many groups.
4. `pd.concat(parts, ignore_index=True)` and merge on the farm id.

Farms in different regions, such as states or countries, should be grouped by region first and then split.

## 6. Put them on a map

- **Up to about 10,000 polygons:** return the GeoDataFrame from a UDF and draw it as a `geojson` layer of a `fused-map` (https://docs.fused.io/skills/FUSED_MAP.md).
  - Keep the list columns in the result. Pick a year in the layer's `sql`, for example `crop[list_position(year, $year)]`.
  - Color by a class column with a categorical `fillColor`.
- **More polygons:** aggregate per H3 cell, for example the mean NDVI of the farm centroids in each res-9 cell, and draw an `h3` layer.
- **Index the farms** with `fused.h3` (https://docs.fused.io/skills/H3.md) when any of these holds:
  - there are hundreds of thousands of farms;
  - the results are queried again and again by area and date;
  - a map has to pan across all of them.

  Otherwise a cached UDF is enough.

## 7. Read the result

Each row holds the caller's columns, then `geometry`, then lists in date order:

- `system_time_start`: the start of each period.
- `n_px`: clear pixels read.
- `<band>_<stat>`: for example `red_mean` and `nir_mean`.

Values:

- **Reflectance** comes as 0 to 1. NDVI is `(nir - red) / (nir + red)` of the means, and NaN on a date with no clear pixel.
- **Classes:** `cropland_mode` is the most common class code. `cropland_counts` is a list of `(code, pixels)` pairs, so the crop's share of the farm is its count divided by the total. Class names come from the CDL legend: https://storage.googleapis.com/earthengine-stac/catalog/USDA/USDA_NASS_CDL.json
- **Long format:** `df.drop(columns="geometry").explode([...list columns...])` gives one row per farm and date.

**Expected scale:** 1,000 Iowa fields of 5 to 195 ha in one area about 20 km across, NDVI every two weeks of April to October 2025 plus crops 2016 to 2025, two calls in parallel. That run takes about 36 s and gives 16 NDVI periods and 10 crop years per farm.

## 8. A UDF to start from

```python
@fused.udf
def udf(farms_url: str = "s3://my-bucket/farms.geojson", ndvi_months: str = "2025-04/2025-10", crop_years: str = "2016/2025"):
    return farm_stats(farms_url, ndvi_months, crop_years)


@fused.cache(cache_max_age="30d")
def farm_stats(farms_url, ndvi_months, crop_years):
    from concurrent.futures import ThreadPoolExecutor
    import geopandas as gpd

    read = gpd.read_parquet if farms_url.lower().endswith((".parquet", ".geoparquet")) else gpd.read_file
    farms = read(farms_url)
    if farms.crs is None:
        farms = farms.set_crs(4326)
    farms = farms.to_crs(4326).explode(index_parts=False).reset_index(drop=True)
    farms["farm"] = [f"farm {i + 1}" for i in range(len(farms))]

    def read_ndvi():
        s = fused.catalog.imagery("hls2-s30", farms, time=ndvi_months, bands=["red", "nir"], output="stats",
                                  composite="biweekly", reducer="median", stats=["mean"])
        s["ndvi"] = [ndvi(r, n) for r, n in zip(s.red_mean, s.nir_mean)]
        return s[["farm", "system_time_start", "ndvi", "n_px"]]

    def read_crops():
        s = fused.catalog.imagery("usda-cdl", farms, time=crop_years, bands=["cropland"], output="stats",
                                  stats=["mode", "counts"])
        s["year"] = [[d.year for d in ds] for ds in s.system_time_start]
        return s[["farm", "year", "cropland_mode", "cropland_counts"]]

    with ThreadPoolExecutor(2) as pool:
        a, b = pool.submit(read_ndvi), pool.submit(read_crops)
        return farms.merge(a.result(), on="farm").merge(b.result(), on="farm")


def ndvi(red, nir):
    import numpy as np

    r, n = np.asarray(red, dtype=float), np.asarray(nir, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        return ((n - r) / (n + r)).tolist()
```

The example canvas's `farm_zonal_stats` adds the rest:

- reading from a public link;
- keeping the largest part of each farm;
- the split from section 5;
- crop names and shares;
- ranking the main crops.

To try a user's farms without writing code, make a copy of the canvas (Make a copy) and paste their link into the Farm time series dashboard. A copy runs on the user's own account, but it still reads public links only. For private files, replace `usda_farms` in the copy with a UDF that reads them. It must take `n_farms` and return the columns `farm`, `id`, `area_ha` and `geometry`. `farm_zonal_stats` caches its result for 30 days per set of arguments, so change `n_farms` or the dates once after the swap, or it returns the Iowa farms again.

## Errors

- **Refused as too large:** split into the number of groups the message gives (section 5).
- **Empty lists:** the collection has no scenes there or in those dates (section 3).
- **Timeout at 120 s:** use fewer farms per call, the cached function, or a batch run.
- **`MultiPolygon` refused:** explode it or keep the largest part (section 2).
