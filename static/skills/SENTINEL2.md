---
name: fused-sentinel2
description: Use when working with Sentinel-2 L2A imagery on Fused through `fused.catalog.imagery`: cloud-free composites, NDVI and other indices, water, burn and crop mapping, time series per field, and turning the result into H3 cells, PNG images, GeoTIFFs, GeoJSON, plots or a map.
---

# Sentinel-2 on Fused

`fused.catalog.imagery("sentinel-2-l2a", ...)` reads Sentinel-2 L2A surface reflectance for any area and dates in one call: cloud-masked composites as H3 cells, pixel arrays or per-polygon statistics. There is no scene search and nothing to download first.

Guide: https://docs.fused.io/guide/working-with-udfs/udf-best-practices/working-with-sentinel-2.md. Every Fused skill, and the rules for every Fused task: https://docs.fused.io/skills/SKILL.md

## Start with Fused Render

Fused Render is the best place to work with Sentinel-2 on Fused: it opens canvases, where each UDF sits next to the map or chart that shows its result. It runs on macOS, Windows and Linux.

Check whether it is installed, as https://docs.fused.io/skills/FUSED_RENDER.md describes before installing. If it is, go on to the next section. If not, install and start it with that skill, then come back here.

The UDFs below also run anywhere the `fused` Python package is installed, but canvases, maps and charts open in Fused Render.

## The collection

`fused.catalog.list()` returns one row per imagery collection with `name`, `bands`, `time_min` and `time_max`. For `sentinel-2-l2a`: bands `B01` to `B09`, `B11`, `B12`, `B8A`, `SCL`, `AOT`, `WVP` and `visual_b1` to `visual_b3` (the three bands of the true-colour image), from 2015-07-11 to 2025-12-31. For 2026 dates use `hls2-s30` (Sentinel-2 harmonized with Landsat, 30 m, bands named `blue`, `green`, `red`, `nir`, `swir1`, `swir2`).

Every call takes an area, dates and bands, and `output` sets the shape of the result:

- `"hex"` (the default): one row per H3 cell and period. Join it to other H3 data or draw it on a map.
- `"chip"`: the pixels as arrays, for images, GeoTIFFs and polygons.
- `"stats"`: one row per polygon, with a value per date, for time series.

## H3 cells: monthly NDVI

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

## Pixels: a true-colour image

```python
@fused.udf
def udf(bounds: fused.types.Bounds = [-93.25, 41.95, -93.15, 42.02]):
    import numpy as np

    bands = ["B04", "B03", "B02"]
    chip = fused.catalog.imagery(
        "sentinel-2-l2a", bounds, time="2024-07", bands=bands,
        mask_clouds=True, composite="all", reducer="median", output="chip",
    ).iloc[0]
    rgb = np.stack([np.frombuffer(chip[b], "<f4").reshape(chip.h, chip.w) for b in bands])
    image = (np.clip(np.nan_to_num(rgb) / 3000, 0, 1) * 255).astype("uint8")
    lons, lats = chip.corners[0::2], chip.corners[1::2]
    return image, [min(lons), min(lats), max(lons), max(lats)]
```

Expect one chip row with `crs`, `geotransform` (GDAL order), `corners` (longitude and latitude of the four corners), `h`, `w` and one column per band as little-endian float32 bytes, NaN where no clear pixel was seen. Here: `crs` is `"EPSG:32615"` and `image.shape == (3, 780, 832)`. Returning the image with the box its corners span lets a map draw it (see [Show it on a map](#show-it-on-a-map)). Without `composite`, there is one row per scene and the bands are int16 with -9999 for no data.

## Statistics per polygon: a time series per field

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

Expect a GeoDataFrame with one row per field: its own columns and geometry, then lists in date order: `system_time_start`, `n_px` and `B04_mean`, `B08_mean` (null on a date with no clear pixel). Here: 2 rows, 24 dates, 9,213 pixels per field. Pass several polygons as a GeoDataFrame or a list of shapely geometries; a list of `(west, south, east, north)` tuples is refused. Past 4,096 polygons or a few hundred thousand vertices, one call reads nearby polygons together in up to 100 requests, one at a time unless you raise `max_workers`. A long date range or widely spread fields are split the same way, with the same result: dates where a `composite` period starts (never for `"all"`), fields into groups of nearby ones.

## Turn the result into a file, shape or plot

The PNG and the plot below come back as HTML. An `iframe` widget with `"src": "{{udf_name}}"` shows it in a canvas.

### A PNG

Encode the `image` from the true-colour UDF with Pillow and return it as HTML:

```python
import base64
import io

from PIL import Image

buf = io.BytesIO()
Image.fromarray(image.transpose(1, 2, 0)).save(buf, "PNG")
return f'<img src="data:image/png;base64,{base64.b64encode(buf.getvalue()).decode()}">'
```

Expect an 832 × 780 RGB PNG.

### A GeoTIFF

```python
def to_geotiff(chip, bands):
    import numpy as np
    import rasterio
    from rasterio.io import MemoryFile

    data = np.stack([np.frombuffer(chip[b], "<f4").reshape(chip.h, chip.w) for b in bands])
    with MemoryFile() as mem:
        with mem.open(
            driver="GTiff", width=chip.w, height=chip.h, count=len(bands), dtype="float32",
            crs=chip.crs, transform=rasterio.Affine.from_gdal(*chip.geotransform), nodata=float("nan"),
        ) as dst:
            dst.write(data)
            dst.descriptions = tuple(bands)
        return mem.read()
```

Call it on a chip row from an `output="chip"` read, for example `to_geotiff(chip, ["B04", "B08"])`, and return the bytes in a column: `pd.DataFrame({"file": ["bands.tif"], "tif": [data]})`. Expect about 5.2 MB for the Iowa box: a 2-band float32 GeoTIFF, 832 × 780 pixels, in `EPSG:32615`, with the bands named `B04` and `B08`.

### GeoJSON: water outlines

```python
@fused.udf
def udf(bounds: fused.types.Bounds = [-114.82, 36.06, -114.72, 36.13]):
    import geopandas as gpd
    import numpy as np
    import rasterio
    from rasterio import features
    from shapely.geometry import shape

    chip = fused.catalog.imagery(
        "sentinel-2-l2a", bounds, time="2024-06", bands=["B03", "B08"],
        mask_clouds=True, composite="all", reducer="median", output="chip",
    ).iloc[0]
    green, nir = (np.frombuffer(chip[b], "<f4").reshape(chip.h, chip.w) for b in ["B03", "B08"])
    water = ((green - nir) / (green + nir) > 0).astype("uint8")
    transform = rasterio.Affine.from_gdal(*chip.geotransform)
    shapes = features.shapes(water, mask=water == 1, transform=transform)
    gdf = gpd.GeoDataFrame(geometry=[shape(g) for g, _ in shapes], crs=chip.crs)
    gdf["area_km2"] = (gdf.area / 1e6).round(3)
    return gdf[gdf.area_km2 >= 0.01].to_crs(4326)
```

Expect a GeoDataFrame of Lake Mead's Boulder Basin in June 2024: 3 polygons, the largest about 45.4 km². A UDF that returns a GeoDataFrame is GeoJSON from its `.geojson` URL (https://docs.fused.io/skills/udf-http.md) and draws as a `geojson` layer on a map.

### A plot: NDVI through a year

```python
@fused.udf
def udf():
    import base64
    import io

    import matplotlib.pyplot as plt
    import pandas as pd
    import shapely

    s = fused.catalog.imagery(
        "sentinel-2-l2a", [shapely.box(-93.22, 41.99, -93.21, 42.00)], time="2024",
        bands=["B04", "B08"], mask_clouds=True, output="stats", stats=["mean"],
    ).iloc[0]
    df = pd.DataFrame({"date": pd.to_datetime(list(s.system_time_start)), "red": s.B04_mean, "nir": s.B08_mean})
    df = df.astype({"red": float, "nir": float}).dropna()
    df["ndvi"] = (df.nir - df.red) / (df.nir + df.red)

    fig, ax = plt.subplots(figsize=(8, 3))
    ax.plot(df.date, df.ndvi, marker="o")
    ax.set_ylabel("NDVI")
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=100, bbox_inches="tight")
    return f'<img src="data:image/png;base64,{base64.b64encode(buf.getvalue()).decode()}">'
```

Expect an HTML `<img>` of the field's NDVI on each clear date of 2024: near 0 in winter, up to about 0.8 from July to September.

## Applications

More applications, with their code, are on the public canvases under [More](#more). Indices from the bands, each `(a - b) / (a + b)`:

- **NDVI**, vegetation and crops: `B08` and `B04`.
- **NDWI**, open water (above 0 is water): `B03` and `B08`.
- **NBR**, burn scars: `B8A` and `B12`. dNBR is NBR before the fire minus NBR after.
- **NDMI**, vegetation moisture: `B08` and `B11`.

### Water area per year

```python
@fused.udf
def udf(bounds: fused.types.Bounds = [-114.85, 36.00, -114.35, 36.30]):
    import h3
    import pandas as pd

    rows = []
    for year in [2020, 2025]:
        cells = fused.catalog.imagery(
            "sentinel-2-l2a", bounds, time=f"{year}-06-01/{year}-06-15", bands=["B03", "B08"],
            mask_clouds=True, composite="all", reducer="median", h3_res=9,
        )
        water = (cells.B03 - cells.B08) / (cells.B03 + cells.B08) > 0
        km2 = sum(h3.cell_area(h3.int_to_str(c), "km^2") for c in cells.hex[water])
        rows.append({"year": year, "water_km2": round(km2, 1)})
    return pd.DataFrame(rows)
```

Expect Lake Mead's open water in early June: 234.1 km² in 2020 and 204.1 km² in 2025.

### Burn severity

```python
@fused.udf
def udf(bounds: fused.types.Bounds = [-118.62, 34.02, -118.50, 34.10]):
    import numpy as np
    import pandas as pd

    def nbr(time):
        chip = fused.catalog.imagery(
            "sentinel-2-l2a", bounds, time=time, bands=["B8A", "B12"],
            mask_clouds=True, composite="all", reducer="median", output="chip",
        ).iloc[0]
        nir, swir = (np.frombuffer(chip[b], "<f4").reshape(chip.h, chip.w) for b in ["B8A", "B12"])
        return (nir - swir) / (nir + swir), chip

    before, chip = nbr("2024-11-15/2025-01-06")
    after, _ = nbr("2025-01-20/2025-03-15")
    dnbr = before - after
    severity = pd.cut(
        pd.Series(dnbr[np.isfinite(dnbr)]), [-np.inf, 0.1, 0.27, 0.44, 0.66, np.inf],
        labels=["unburned", "low", "moderate-low", "moderate-high", "high"],
    )
    pixel_km2 = abs(chip.geotransform[1] * chip.geotransform[5]) / 1e6
    return (severity.value_counts(sort=False) * pixel_km2).round(1).rename_axis("severity").reset_index(name="km2")
```

Expect the January 2025 Palisades fire in 5 rows: 36.9 km² unburned, 14.8 low, 10.4 moderate-low, 18.8 moderate-high and 20.7 high.

## Show it on a map

A `fused-map` widget draws the true-colour UDF above as a `raster` layer and NDVI cells as an `h3` layer. Save the true-colour UDF as `true_color` and this one as `ndvi_hex`:

```python
@fused.udf
def udf(bounds: fused.types.Bounds = [-93.25, 41.95, -93.15, 42.02]):
    df = fused.catalog.imagery(
        "sentinel-2-l2a", bounds, time="2024-07", bands=["B04", "B08"],
        mask_clouds=True, composite="all", reducer="median", h3_res=10,
    )
    df["ndvi"] = (df.B08 - df.B04) / (df.B08 + df.B04)
    return df[["hex", "ndvi"]]
```

Add the widget as `ndvi_map`, with the edges `["ndvi_hex", "ndvi_map"]` and `["true_color", "ndvi_map"]` in `canvas.toml`:

```json
{
  "type": "fused-map",
  "props": {
    "basemap": "mapbox://styles/mapbox/dark-v11",
    "centerLng": -93.2, "centerLat": 41.985, "zoom": 12,
    "layers": [
      {
        "id": "ndvi", "name": "NDVI, July 2024", "type": "h3", "h3Column": "hex",
        "udf": "{{ndvi_hex}}", "tooltip": ["ndvi"], "legend": {"title": "NDVI"},
        "style": {"fillColor": {"type": "continuous", "attr": "ndvi", "palette": "Emrld", "domain": [0, 0.9]}, "opacity": 0.8}
      },
      {"id": "true_color", "name": "True colour, July 2024", "type": "raster", "udf": "{{true_color}}"}
    ]
  }
}
```

Expect the true-colour image of the Iowa farmland with 4,343 NDVI cells on top and an NDVI legend from 0 to 0.9. The `hex` column draws as the catalog returns it. Other layer types and styles: https://docs.fused.io/skills/FUSED_MAP.md and https://docs.fused.io/skills/h3/map.md.

## Errors

- A `composite` or `reducer` that does not exist raises `ValueError`, and the message lists the allowed values.
- A misspelled collection or band name does not raise: the result comes back empty. Check names with `fused.catalog.list()` when a read returns no rows.
- No scene in the area and dates also returns an empty DataFrame.

## More

- **Examples** (public canvases, overview at https://docs.fused.io/examples/sentinel-2.md): composites, monthly images, time series and H3 cells for any area https://www.fused.io/canvas/fc_fused/Sentinel2_Explorer; NDVI time series grouped per farm field https://www.fused.io/canvas/fc_fused/temporal_pixel_analysis; land-cover clustering (K-means), burn severity, lake water change on H3, a monthly timelapse and field phenology (weekly NDVI per field with its growing seasons) https://www.fused.io/canvas/fc_fused/Sentinel2_Algorithms

Contains modified Copernicus Sentinel data.
