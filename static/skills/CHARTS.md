---
name: fused-charts
description: Use when charting a UDF's output in a Fused canvas: a JSON-UI chart widget (`line-chart`, `bar-chart`, `scatter-chart`, `donut-chart`, `heatmap-chart`, stacked charts, `metric`) that runs SQL over `{{udf_name}}`, or a UDF that returns its own HTML chart (Chart.js, Plotly, D3), with inputs that set UDF parameters.
---

# Charts on Fused

A chart in a canvas draws a UDF's output, in one of three ways:

- **Chart widget**: a JSON-UI node that runs DuckDB SQL over `{{udf_name}}` in the browser. No chart code. Use it first.
- **UDF that returns HTML**: for anything a widget can't draw (bands, mixed chart types, annotations, custom interaction). The UDF builds the page with Chart.js, Plotly or D3 and returns it as a `str`, which the canvas shows as HTML.
- **HTML template node**: an `.html` node for a page you control fully, such as D3, or one that calls UDFs from JavaScript.

Rules for every Fused task (accounts, errors, expected outputs): https://docs.fused.io/skills/SKILL.md

References: https://docs.fused.io/widget-api/overview (every widget and prop), https://docs.fused.io/examples/creating-charts (all three ways, live). Canvas files (`canvas.toml`, UDF and widget files, pushing) and widget JSON rules: https://github.com/fusedio/skills (`canvas-toml`, `json-ui-schemas`, `html-template-nodes`).

## The user's own data: ask first

With no task, or for the user's own data:

1. Ask where the data is and what question the chart should answer, unless they said. With no data at hand, offer the NYC 311 example below.
2. Run the data UDF and read its columns and row count. Then pick the chart from the table below and propose it, with the SQL, and wait for their OK.
3. Build it, push the canvas and give the user its URL.

## Start with Fused Render

Fused Render opens canvases, where each UDF sits next to the chart that shows its result. It runs on macOS, Windows and Linux.

Check whether it is installed, as https://docs.fused.io/skills/FUSED_RENDER.md describes before installing. If it is, go on to the next section. If not, install and start it with that skill, then come back here.

## Example: NYC 311 calls, Lower Manhattan

Canvas folder:

```
NYC_311_Charts/
  canvas.toml
  nyc311_daily.py    # data UDF
  daily_calls.json   # line-chart widget
```

`nyc311_daily.py`:

```python
@fused.udf
def udf(
    min_lng: float = -74.02,
    min_lat: float = 40.70,
    max_lng: float = -73.93,
    max_lat: float = 40.80,
    month_min: str = "2024-06",
    month_max: str = "2024-07",
):
    df = fused.h3.query(
        "s3://fused-asset/data/nyc311/",
        bbox=(min_lng, min_lat, max_lng, max_lat),
        partition_range={"month": (month_min, month_max)},
        columns=["created_date", "complaint_type"],
    )
    df["date"] = df["created_date"].dt.date
    daily = df.groupby(["date", "complaint_type"]).size().reset_index(name="calls")
    return daily.sort_values(["date", "complaint_type"]).reset_index(drop=True)
```

`daily_calls.json`:

```json
{
  "type": "line-chart",
  "props": {
    "title": "311 calls per day, Lower Manhattan",
    "sql": "SELECT strftime(date, '%Y-%m-%d') AS label, SUM(calls) AS value FROM {{nyc311_daily}} GROUP BY 1 ORDER BY 1",
    "showArea": false
  }
}
```

Expect one line of 61 points, from 2024-06-01 to 2024-07-31, between about 1,100 and 1,910 calls a day.

`canvas.toml` has one node per file and the edge `["nyc311_daily", "daily_calls"]`.

```bash
fused workbench run "" nyc311_daily.py    # check the data first
fused workbench canvas validate .
fused workbench canvas push .
```

- `s3://fused-asset/data/nyc311/` is public and indexed, partitioned by `month` (`"2010-01"` to `"2025-12"`). Always give a place and a month range: the full dataset is 39.6 million calls.
- `nyc311_daily` counts 99,240 calls into 5,951 rows (61 days × 158 complaint types) with columns `date`, `complaint_type`, `calls`. Count in the UDF, not in the widget: the browser gets thousands of rows, not every call.
- `date` holds Python `datetime.date` values. In widget SQL, format it with `strftime(date, '%Y-%m-%d')`, or the axis shows `2024-06-01T00:00:00.000Z`. In Python, convert it with `.astype(str)` or `strftime` before `json.dumps`, or it raises `TypeError`.
- The chart draws 61 points, from about 1,100 to 1,910 calls a day, lower every weekend.
- A UDF that calls `fused.run("nyc311_daily")` by name works only inside the pushed canvas. `fused workbench run "" other.py` fails with `UDF not found`, so test that logic with the data code inlined.

## Pick a chart

Every chart widget needs `sql`. Alias the columns to the names it reads:

| Widget | Use for | SQL columns |
|---|---|---|
| `line-chart` | A value over time | `label` (x), `value` (y), optional `series` (one line each) |
| `bar-chart` | Compare categories | `label`, `value` |
| `stacked-bar-chart` | Categories split into parts | `label`, `series`, `value` |
| `stacked-area-chart` | Parts of a total over time | `label`, `series`, `value` |
| `scatter-chart` | Two numbers against each other | `x`, `y`, optional `series`, `size`, `label` |
| `donut-chart` | Shares of a whole, few slices | `label`, `value` |
| `heatmap-chart` | A value over two categories | `x`, `y`, `value` |
| `metric` | One KPI | the first column of the first row |

- Aggregate in the SQL (`GROUP BY`, `ORDER BY`, `LIMIT`), not in the browser: send a chart tens to hundreds of points, not every row.
- `line-chart` and `bar-chart` start the y-axis at 0. Set `"beginAtZero": false` for values such as temperatures.
- `bar-chart` has no `xAxisField` or `yAxisField` prop. Only the column aliases pick the axes.
- Check every widget file with `fused workbench json-ui validate <file>.json`, and read a widget's props with `fused workbench json-ui schemas <widget>`.

## Inputs

An input widget with `param` sets that canvas parameter. Every UDF with a parameter of that name runs again, and SQL reads it as `$param_name`. Draw an edge from the input to the UDFs it drives.

```json
{"type": "slider", "props": {"label": "Rolling average (days)", "param": "avg_days", "min": 1, "max": 14, "step": 1, "defaultValue": 7}}
```

Expect a slider from 1 to 14, set to 7. Moving it runs again every UDF with an `avg_days` parameter.

Other inputs: `dropdown` (static `options` or SQL), `number-input`, `text-input`, `datetime-input`, `button`.

## Custom chart: a UDF that returns HTML

Use this when the chart needs more than one widget can draw. Do the data work in pandas, then put the result in the page as JSON. Keep the page in a plain string with a `__DATA__` placeholder and fill it with `str.replace`, so the braces of the CSS and JavaScript need no escaping:

```python
@fused.udf
def udf(avg_days: int = 7):
    import json

    df = fused.run("nyc311_daily")
    daily = df.groupby("date")["calls"].sum()
    data = {
        "labels": [str(d) for d in daily.index],
        "calls": daily.tolist(),
        "avg": daily.rolling(avg_days, min_periods=1).mean().round(0).tolist(),
    }
    return HTML.replace("__DATA__", json.dumps(data))


HTML = """<!DOCTYPE html><html><head><meta charset="UTF-8">
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script></head>
<body style="margin:0;height:100vh;background:#121212"><canvas id="c"></canvas><script>
const d = __DATA__;
new Chart(document.getElementById("c"), {
  data: {labels: d.labels, datasets: [
    {type: "line", label: "Average", data: d.avg, borderColor: "#E8FF59", pointRadius: 0},
    {type: "bar", label: "Calls", data: d.calls, backgroundColor: "#4C7BD9"}]},
  options: {maintainAspectRatio: false}
});
</script></body></html>"""
```

- `tolist()` turns NumPy numbers into Python ones. `json.dumps` raises `TypeError` on NumPy `int64` values and on dates.
- If you use an f-string instead, double every `{` and `}` of the CSS and JavaScript.
- Pin the library version in the CDN URL (`chart.js@4.4.0`). The page has no local files: inline everything else.
- Keep the data small: aggregate first, as above (61 rows here).
- Write non-ASCII text as HTML entities (`&deg;C`) or JavaScript escapes (`"\u00b0C"`).
- More examples (a cross-filtered bubble chart from widgets, linked Plotly charts from a UDF, D3 from an HTML template): https://docs.fused.io/examples/creating-charts
- A share link (`https://www.fused.io/share/fc_<token>/<node>`) works for widget nodes only: for a UDF it shows "This shared widget is unavailable". To share or embed the chart with its inputs, put it in a widget: an `iframe` widget with `"src": "{{calls_chart?avg_days=$avg_days}}"`, next to the slider in a `div`. Or link the UDF's own page, `https://udf.ai/fc_<token>/<udf_name>.html?avg_days=3`.
- For a page that calls UDFs from JavaScript, keeps state between changes or filters with a map, write an HTML template node instead: the `html-template-nodes` skill at https://github.com/fusedio/skills.

## More

- **Widgets from a share URL** (charts over an existing canvas, no canvas edit) → https://docs.fused.io/skills/WIDGET.md
- **Maps** → https://docs.fused.io/skills/FUSED_MAP.md
- **Large datasets** (query any area or time window in seconds, as `nyc311_daily` does) → https://docs.fused.io/skills/H3.md
