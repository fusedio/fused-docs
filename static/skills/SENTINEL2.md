---
name: fused-sentinel2
description: Use when working with Sentinel-2 L2A imagery on Fused through `fused.catalog.imagery`: cloud-free composites, NDVI and other indices, time series per area or per field, images as arrays, or H3 cells.
---

# Sentinel-2 on Fused

`fused.catalog.imagery("sentinel-2-l2a", ...)` reads Sentinel-2 L2A surface reflectance for any area and dates in one call: cloud-masked composites, per-polygon statistics, or H3 cells. There is no scene search and nothing to download first. Rules for every Fused task (accounts, errors, expected outputs): https://docs.fused.io/skills/SKILL.md

Guide: https://docs.fused.io/guide/working-with-udfs/udf-best-practices/working-with-sentinel-2.md

## The collection

`fused.catalog.list()` returns one row per imagery collection with `name`, `bands`, `time_min` and `time_max`. For `sentinel-2-l2a`: bands `B01` to `B09`, `B11`, `B12`, `B8A`, `SCL`, `AOT`, `WVP` and `visual_b1` to `visual_b3` (the three bands of the true-colour image), from 2015-07-11 to 2025-12-31. For 2026 dates use `hls2-s30` (Sentinel-2 harmonized with Landsat, 30 m, bands named `blue`, `green`, `red`, `nir`, `swir1`, `swir2`).

## Monthly NDVI on H3 cells

```python
@fused.udf
def udf(bounds: fused.types.Bounds = [-93.25, 41.95, -93.15, 42.02]):
    df = fused.catalog.imagery(
        "sentinel-2-l2a",
        bounds,
        time="2024-06/2024-07",
        bands=["B04", "B08"],
        mask_clouds=True,
        composite="month",
        reducer="median",
        h3_res=10,
    )
    df["ndvi"] = (df["B08"] - df["B04"]) / (df["B08"] + df["B04"])
    return df
```

Expect a DataFrame with `hex`, `system_time_start` (the first day of each month), `B04`, `B08` and `ndvi`, one row per cell and month. Here: 8,686 rows, 4,343 cells for each of the 2 months. Join it to any other H3 table on `hex`.

- `time`: a year (`"2024"`), a month, a day or a `"start/end"` range.
- `composite`: `"day"`, `"weekly"`, `"biweekly"`, `"month"`, `"year"` or `"all"`. `reducer`: `"median"`, `"mean"`, `"min"`, `"max"`, `"first"` or `"last"`.
- `h3_res`: default 13 for 10 m bands. Use 9 to 11 for areas larger than a few kilometres.

## A composite image as an array

```python
@fused.udf
def udf():
    import numpy as np

    chips = fused.catalog.imagery(
        "sentinel-2-l2a",
        (-93.25, 41.95, -93.15, 42.02),
        time="2024-07",
        bands=["B04", "B03", "B02"],
        mask_clouds=True,
        composite="all",
        reducer="median",
        output="chip",
    )
    row = chips.iloc[0]
    rgb = np.stack([np.frombuffer(row[b], "<f4").reshape(row.h, row.w) for b in ["B04", "B03", "B02"]])
    return rgb, [-93.25, 41.95, -93.15, 42.02]
```

Expect one chip row with `crs`, `geotransform` (GDAL order), `corners` (longitude and latitude of the four corners), `h`, `w` and one column per band as little-endian float32 bytes, NaN where no clear pixel was seen. Here: `crs` is `"EPSG:32615"` and `rgb.shape == (3, 780, 832)`. Without `composite`, there is one row per scene and the bands are int16 with -9999 for no data.

## Time series per field

```python
@fused.udf
def udf():
    import geopandas as gpd
    import shapely

    fields = gpd.GeoDataFrame(
        {"field": ["north", "south"]},
        geometry=[
            shapely.box(-93.22, 41.99, -93.21, 42.00),
            shapely.box(-93.20, 41.97, -93.19, 41.98),
        ],
        crs=4326,
    )
    return fused.catalog.imagery(
        "sentinel-2-l2a",
        fields,
        time="2024-04/2024-07",
        bands=["B04", "B08"],
        output="stats",
        stats=["mean"],
    )
```

Expect a GeoDataFrame with one row per field: its own columns and geometry, then lists in date order: `system_time_start`, `n_px` and `B04_mean`, `B08_mean` (null on a date with no clear pixel). Here: 2 rows, 9,213 pixels per field. Pass several polygons as a GeoDataFrame or a list of shapely geometries; a list of `(west, south, east, north)` tuples is refused. At most 4,096 polygons per call.

## Errors

- A `composite` or `reducer` that does not exist raises `ValueError`, and the message lists the allowed values.
- A misspelled collection or band name does not raise: the result comes back empty. Check names with `fused.catalog.list()` when a read returns no rows.
- No scene in the area and dates also returns an empty DataFrame.

## More

- **Examples** (public canvases, overview at https://docs.fused.io/examples/sentinel-2.md): composites, monthly images, time series and H3 cells for any area https://www.fused.io/canvas/fc_fused/Sentinel2_Explorer; NDVI time series grouped per farm field https://www.fused.io/canvas/fc_fused/temporal_pixel_analysis; land-cover clustering, burn severity, water change, a timelapse and field phenology https://www.fused.io/canvas/fc_fused/Sentinel2_Algorithms

Contains modified Copernicus Sentinel data.
